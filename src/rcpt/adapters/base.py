from abc import ABC, abstractmethod


class RouterAdapter(ABC):
    # Why the last connect() failed, in words an operator can act on (shown in the deploy/preview log).
    last_error: str = ""

    @staticmethod
    def connect_timeout() -> float:
        """SSH connect timeout from Settings ("Timeout (seconds)"); falls back to 6s."""
        try:
            from rcpt.services.config_service import ConfigService
            return float(ConfigService.load_config().get("timeout_seconds") or 6)
        except Exception:
            return 6.0

    @staticmethod
    def describe_error(exc: Exception) -> str:
        import socket
        name = type(exc).__name__
        if name == "HostKeyVerificationError":
            return str(exc)
        if name == "BadHostKeyException":
            return f"SECURITY ALERT: the router's SSH host key has CHANGED since it was trusted ({exc}). Verify the device before removing the old key from known_hosts."
        if name == "AuthenticationException":
            return "Authentication failed: check the SSH username and password."
        if isinstance(exc, (socket.timeout, TimeoutError)):
            return "Connection timed out: the router did not answer (check IP, routing, firewall, or raise the timeout in Settings)."
        if isinstance(exc, ConnectionRefusedError) or "refused" in str(exc).lower():
            return "Connection refused: SSH is not enabled on that port."
        return f"{name}: {exc}" if str(exc) else name

    @abstractmethod
    def connect(self, host: str, username: str, password: str, port: int = 22) -> bool:
        """Establish connection to target router."""
        pass

    @abstractmethod
    def get_configuration(self) -> str:
        """Retrieve current running configuration."""
        pass

    @abstractmethod
    def deploy_configuration(self, config_text: str) -> dict:
        """Apply CLI configuration to router."""
        pass

    @abstractmethod
    def verify_configuration(self) -> dict:
        """Run post-deployment validation checks."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close active session cleanly."""
        pass