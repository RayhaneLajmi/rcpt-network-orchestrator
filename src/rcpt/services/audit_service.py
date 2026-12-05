import hashlib
import csv
from sqlalchemy import text
from rcpt.database.connection import SessionLocal, engine
from rcpt.core.models.entities import DeploymentLog


def ensure_audit_schema() -> None:
    try:
        with engine.begin() as conn:
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(deployment_logs)")).fetchall()]
            if cols and "device_id" not in cols:
                conn.execute(text("ALTER TABLE deployment_logs ADD COLUMN device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL"))
    except Exception:
        pass


ensure_audit_schema()


class AuditService:
    @staticmethod
    def log_deployment(
        target_hostname: str,
        vendor: str,
        config_content: str,
        status: str,
        service_order_id: int = None,
        device_id: int = None,
        performed_by: str | None = None,
    ):
        sha256_hash = hashlib.sha256(config_content.encode("utf-8")).hexdigest()

        with SessionLocal() as db:
            log_entry = DeploymentLog(
                target_hostname=target_hostname,
                vendor=vendor,
                sha256_hash=sha256_hash,
                status=status,
                service_order_id=service_order_id,
                device_id=device_id,
                performed_by=performed_by,
            )
            db.add(log_entry)
            db.commit()
            db.refresh(log_entry)
            return log_entry

    @staticmethod
    def get_all_logs():
        with SessionLocal() as db:
            return db.query(DeploymentLog).order_by(DeploymentLog.timestamp.desc()).all()

    @staticmethod
    def export_logs_to_csv(file_path: str) -> bool:
        logs = AuditService.get_all_logs()
        try:
            with open(file_path, mode="w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Log ID", "Timestamp (UTC)", "Ticket ID", "Device ID", "Target Hostname", "Vendor", "SHA-256 Digest", "Status", "Performed By"])
                for log in logs:
                    writer.writerow([
                        log.id,
                        log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "",
                        log.service_order_id or "N/A",
                        log.device_id or "N/A",
                        log.target_hostname,
                        log.vendor,
                        log.sha256_hash,
                        log.status,
                        log.performed_by or "",
                    ])
            return True
        except Exception as e:
            print(f"Export CSV Error: {e}")
            return False