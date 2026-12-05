import hashlib
import datetime

class AuditLogger:
    @staticmethod
    def calculate_sha256(config_text: str) -> str:
        """Generate a cryptographic fingerprint of the configuration."""
        return hashlib.sha256(config_text.encode('utf-8')).hexdigest()

    @staticmethod
    def create_audit_record(hostname: str, vendor: str, config_text: str, success: bool) -> dict:
        """Create an immutable audit record for the deployment."""
        return {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "target": hostname,
            "vendor": vendor,
            "sha256_hash": AuditLogger.calculate_sha256(config_text),
            "status": "SUCCESS" if success else "FAILED"
        }