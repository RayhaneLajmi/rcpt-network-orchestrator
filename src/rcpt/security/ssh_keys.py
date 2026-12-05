import os
from pathlib import Path
import paramiko


class HostKeyVerificationError(Exception):
    """Raised when a remote router's SSH host key is unknown or has changed."""


class KnownHostsPolicy(paramiko.MissingHostKeyPolicy):
    """Verifies SSH host keys against ~/.rcpt/known_hosts and system known_hosts."""

    def __init__(self, known_hosts_path: Path, trust_on_first_use: bool = False):
        self.known_hosts_path = known_hosts_path
        self.trust_on_first_use = trust_on_first_use

    def missing_host_key(self, client: paramiko.SSHClient, hostname: str, key: paramiko.PKey) -> None:
        host_keys = client.get_host_keys()
        existing = host_keys.lookup(hostname)
        if existing and key.get_name() in existing:
            stored_key = existing[key.get_name()]
            if stored_key != key:
                raise HostKeyVerificationError(
                    f"SECURITY ALERT: SSH host key for {hostname} has CHANGED! Possible MITM attack."
                )
            return

        if self.trust_on_first_use or os.environ.get("RCPT_TRUST_FIRST_SSH") == "1" or _trust_first_use_setting():
            self.known_hosts_path.parent.mkdir(parents=True, exist_ok=True)
            host_keys.add(hostname, key.get_name(), key)
            host_keys.save(str(self.known_hosts_path))
            return

        raise HostKeyVerificationError(
            f"Unknown SSH host key for {hostname} ({key.get_name()}). An admin can turn on "
            f"\"Trust new routers automatically\" in Settings, or add the key to {self.known_hosts_path} "
            f"(e.g. ssh-keyscan {hostname} >> known_hosts)."
        )


def _trust_first_use_setting() -> bool:
    try:
        from rcpt.services.config_service import ConfigService
        return bool(ConfigService.load_config().get("ssh_trust_first_use"))
    except Exception:
        return False


def configure_ssh_client(client: paramiko.SSHClient, trust_on_first_use: bool = False) -> Path:
    from rcpt.paths import rcpt_home
    known_hosts = rcpt_home() / "known_hosts"
    known_hosts.parent.mkdir(parents=True, exist_ok=True)
    if not known_hosts.exists():
        known_hosts.touch()

    client.load_system_host_keys()
    client.load_host_keys(str(known_hosts))
    client.set_missing_host_key_policy(
        KnownHostsPolicy(known_hosts_path=known_hosts, trust_on_first_use=trust_on_first_use)
    )
    return known_hosts