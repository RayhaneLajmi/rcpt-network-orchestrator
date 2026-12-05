from rcpt.services.backup_service import BackupService
from rcpt.adapters.factory import AdapterFactory
from rcpt.core.integrity.hasher import ConfigIntegrity
from rcpt.security.audit import AuditLogger
from rcpt.security.vault import CredentialVault
from rcpt.services.audit_service import AuditService
from rcpt.services.rollback_service import RollbackService


class SSHService:
    """Unified multi-vendor execution engine powered by AdapterFactory, Vault, and Rollback."""

    @staticmethod
    def _resolve_transport(host: str, port: int) -> str:
        h = str(host or "").strip()
        if h.upper().startswith("COM") or h.startswith("/dev/tty") or h.startswith("/dev/cu."):
            return "serial"
        return "ssh"

    @classmethod
    def fetch_running_config(cls, host: str, port: int, username: str, password: str, vendor: str) -> tuple[bool, str]:
        vault = CredentialVault()
        plain_password = vault.decrypt(password)
        transport = cls._resolve_transport(host, port)
        adapter = AdapterFactory.get_adapter(vendor, transport=transport)

        if adapter.connect(host=host, username=username, password=plain_password, port=port):
            try:
                config = adapter.get_configuration()
                if not config or not config.strip():
                    return False, f"! Connected to {host} ({vendor}), but device returned an empty running configuration."
                return True, config
            finally:
                adapter.disconnect()

        reason = getattr(adapter, "last_error", "") or "no further detail"
        return False, f"! ERROR: Unable to connect to {host}:{port} ({vendor}) to fetch live running configuration. Reason: {reason}"

    @classmethod
    def execute_with_rollback(
        cls,
        host: str,
        port: int,
        username: str,
        password: str,
        config_commands: str,
        vendor: str,
        hostname: str | None = None,
        service_order_id: int | None = None,
        device_id: int | None = None,
        record_audit: bool = True,
        performed_by: str | None = None,
    ) -> tuple[bool, str, bool, object]:
        console_log: list[str] = []
        target_label = hostname or host
        vault = CredentialVault()
        plain_password = vault.decrypt(password)
        transport = cls._resolve_transport(host, port)
        adapter = AdapterFactory.get_adapter(vendor, transport=transport)

        console_log.append(f"[CONNECTING] Opening {transport.upper()} session to {host}:{port} ({vendor})...")
        if not adapter.connect(host=host, username=username, password=plain_password, port=port):
            reason = getattr(adapter, "last_error", "") or "Verify cable, subnet, host key, and credentials."
            console_log.append(f"[CONNECTION FAILED] Could not reach {host}:{port}. {reason}")
            log_entry = None
            if record_audit:
                log_entry = cls._record_audit(target_label, vendor, config_commands, "FAILED", service_order_id, device_id, performed_by)
            return False, "\n".join(console_log), False, log_entry

        rollback_triggered = False
        final_status = "FAILED"
        success = False
        snapshot_config = ""

        try:
            console_log.append("[PRE-CHECK] Capturing live running configuration snapshot...")
            snapshot_config = adapter.get_configuration()
            if not snapshot_config or not snapshot_config.strip():
                raise RuntimeError("Pre-check snapshot is empty; aborting deployment to guarantee recoverability.")

            pre_hash = ConfigIntegrity.fingerprint(snapshot_config)
            console_log.append(f"[PRE-CHECK OK] Snapshot captured (SHA-256: {pre_hash[:16]}...).")

            console_log.append("[DEPLOYING] Pushing candidate configuration payload...")
            deploy_result = adapter.deploy_configuration(config_commands)
            console_log.append(deploy_result.get("log", ""))

            has_failed, error_reason = RollbackService.detect_execution_failure(
                deploy_result.get("log", ""), vendor
            )
            if not deploy_result.get("success", False) or has_failed:
                reason = error_reason or "Adapter reported deployment failure."
                console_log.append(f"\n[FAILURE DETECTED] {reason}")
                rollback_triggered, final_status = cls._perform_rollback(
                    adapter, vendor, snapshot_config, config_commands, console_log
                )
                success = False
            else:
                verify_info = adapter.verify_configuration()
                post_config = adapter.get_configuration()
                state_ok, missing_items = RollbackService.verify_applied_state(post_config, config_commands)
                if not state_ok:
                    console_log.append(f"\n[VERIFY FAILED] Expected configuration items missing on router: {missing_items}")
                    rollback_triggered, final_status = cls._perform_rollback(
                        adapter, vendor, snapshot_config, config_commands, console_log
                    )
                    success = False
                else:
                    post_hash = ConfigIntegrity.fingerprint(post_config)
                    console_log.append(f"[VERIFY OK] Post-push state confirmed: {verify_info} (SHA-256: {post_hash[:16]}...).")
                    final_status = "SUCCESS"
                    success = True
        except Exception as e:
            console_log.append(f"\n[CRITICAL ERROR] Unexpected execution exception: {e}")
            if snapshot_config and snapshot_config.strip():
                rollback_triggered, final_status = cls._perform_rollback(
                    adapter, vendor, snapshot_config, config_commands, console_log
                )
            else:
                final_status = "FAILED"
            success = False
        finally:
            adapter.disconnect()

        log_entry = None
        if record_audit:
            log_entry = cls._record_audit(target_label, vendor, config_commands, final_status, service_order_id, device_id, performed_by)
            console_log.append(
                f"\n--- AUDIT TRAIL ---\n"
                f"Log ID:    #{log_entry.id}\n"
                f"Ticket ID: #{log_entry.service_order_id or 'N/A'}\n"
                f"Target:    {log_entry.target_hostname} ({vendor})\n"
                f"SHA-256:   {log_entry.sha256_hash}\n"
                f"Status:    {log_entry.status}"
            )
        return success, "\n".join(console_log), rollback_triggered, log_entry

    @staticmethod
    def _perform_rollback(adapter, vendor: str, snapshot_config: str, failed_commands: str, console_log: list[str]) -> tuple[bool, str]:
        console_log.append("[ROLLBACK INITIATED] Restoring pre-check snapshot...")
        try:
            rollback_cmds = RollbackService.generate_rollback_commands(vendor, snapshot_config, failed_commands)
            rb_result = adapter.deploy_configuration(rollback_cmds)
            rb_log = rb_result.get("log", "")
            console_log.append(rb_log)
            rb_err, _ = RollbackService.detect_execution_failure(rb_log, vendor)
            if not rb_result.get("success", False) or rb_err:
                console_log.append("[ROLLBACK FAILED] Router rejected rollback commands; manual intervention required.")
                return True, "ROLLBACK_FAILED"
            console_log.append("[ROLLBACK VERIFIED] Previous router configuration restored.")
            return True, "ROLLED_BACK"
        except Exception as rb_exc:
            console_log.append(f"[ROLLBACK FAILED] Exception during rollback: {rb_exc}")
            return True, "ROLLBACK_FAILED"

    @staticmethod
    def _record_audit(
        target: str,
        vendor: str,
        config_text: str,
        status: str,
        service_order_id: int | None = None,
        device_id: int | None = None,
        performed_by: str | None = None,
    ):
        AuditLogger.create_audit_record(target, vendor, config_text, status == "SUCCESS")
        return AuditService.log_deployment(
            target_hostname=target,
            vendor=vendor,
            config_content=config_text,
            status=status,
            service_order_id=service_order_id,
            device_id=device_id,
            performed_by=performed_by,
        )