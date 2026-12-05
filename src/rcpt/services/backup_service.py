import datetime
import hashlib
import re
from pathlib import Path
from rcpt.database.connection import SessionLocal, engine, Base
from rcpt.core.models.entities import ConfigSnapshot
from rcpt.paths import rcpt_home


Base.metadata.create_all(bind=engine)


class BackupService:
    _DEFAULT_BACKUP_DIR = None  # resolved per call: RCPT_HOME/backups

    @classmethod
    def save_snapshot(
        cls,
        target_hostname: str,
        vendor: str,
        config_text: str,
        device_id: int | None = None,
        service_order_id: int | None = None,
        backup_dir: Path | None = None,
    ) -> ConfigSnapshot:
        if not config_text or not config_text.strip():
            raise ValueError("Cannot persist an empty configuration snapshot.")

        target_dir = backup_dir or cls._DEFAULT_BACKUP_DIR or (rcpt_home() / "backups")
        target_dir.mkdir(parents=True, exist_ok=True)

        sha256_hash = hashlib.sha256(config_text.encode("utf-8")).hexdigest()
        safe_host = re.sub(r"[^a-zA-Z0-9._-]+", "_", target_hostname or "router")
        ts = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")
        file_path = target_dir / f"{safe_host}_{ts}_{sha256_hash[:8]}.cfg"
        file_path.write_text(config_text, encoding="utf-8")

        with SessionLocal() as db:
            snap = ConfigSnapshot(
                device_id=device_id,
                service_order_id=service_order_id,
                target_hostname=target_hostname,
                vendor=vendor,
                sha256_hash=sha256_hash,
                file_path=str(file_path),
                config_text=config_text,
            )
            db.add(snap)
            db.commit()
            db.refresh(snap)
            return snap

    @staticmethod
    def get_snapshots_for_device(device_id: int | None = None, hostname: str | None = None) -> list[ConfigSnapshot]:
        with SessionLocal() as db:
            q = db.query(ConfigSnapshot)
            if device_id is not None and hostname:
                q = q.filter((ConfigSnapshot.device_id == device_id) | (ConfigSnapshot.target_hostname == hostname))
            elif device_id is not None:
                q = q.filter(ConfigSnapshot.device_id == device_id)
            elif hostname:
                q = q.filter(ConfigSnapshot.target_hostname == hostname)
            return q.order_by(ConfigSnapshot.created_at.desc()).all()

    @staticmethod
    def get_all_snapshots() -> list[ConfigSnapshot]:
        with SessionLocal() as db:
            return db.query(ConfigSnapshot).order_by(ConfigSnapshot.created_at.desc()).all()
