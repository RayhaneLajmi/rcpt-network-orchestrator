import hashlib


class ConfigIntegrity:
    """Computes normalized SHA-256 fingerprints to verify configuration state before/after push."""

    @staticmethod
    def normalize(config_text: str) -> str:
        lines = [line.rstrip() for line in (config_text or "").splitlines() if line.strip()]
        return "\n".join(lines)

    @classmethod
    def fingerprint(cls, config_text: str) -> str:
        normalized = cls.normalize(config_text)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @classmethod
    def has_drifted(cls, baseline_config: str, current_config: str) -> bool:
        return cls.fingerprint(baseline_config) != cls.fingerprint(current_config)