from rcpt.security.ssh_keys import configure_ssh_client
import paramiko
from rcpt.adapters.base import RouterAdapter


class MikroTikROSAdapter(RouterAdapter):
    """Real SSH CLI driver for MikroTik RouterOS devices."""

    def __init__(self):
        self.client: paramiko.SSHClient | None = None
        self.host: str | None = None
        self.connected: bool = False

    def connect(self, host: str, username: str, password: str, port: int = 22) -> bool:
        self.host = host
        self.last_error = ""
        try:
            self.client = paramiko.SSHClient()
            configure_ssh_client(self.client)
            self.client.connect(
                hostname=host,
                port=port,
                username=username,
                password=password,
                timeout=self.connect_timeout(),
                look_for_keys=False,
                allow_agent=False,
            )
            self.connected = True
            return True
        except Exception as exc:
            self.connected = False
            self.last_error = self.describe_error(exc)
            self.client = None
            return False

    def get_configuration(self) -> str:
        if not self.connected or not self.client:
            return ""
        try:
            _, stdout, _ = self.client.exec_command("/export terse", timeout=10)
            return stdout.read().decode("utf-8", errors="replace").strip()
        except Exception:
            return ""

    def deploy_configuration(self, config_text: str) -> dict:
        if not self.connected or not self.client:
            return {"success": False, "log": "[MIKROTIK] Not connected to target device."}

        logs: list[str] = []
        for raw_line in config_text.splitlines():
            cmd = raw_line.strip()
            if not cmd or cmd.startswith("#"):
                continue
            try:
                _, stdout, stderr = self.client.exec_command(cmd, timeout=8)
                out = stdout.read().decode("utf-8", errors="replace").strip()
                err = stderr.read().decode("utf-8", errors="replace").strip()
                combined = f"{out} {err}".strip()
                logs.append(f"> {cmd}\n{combined}" if combined else f"> {cmd} [OK]")
                if any(k in combined.lower() for k in ("bad command", "syntax error", "failure:", "expected end of command")):
                    return {
                        "success": False,
                        "log": f"[MIKROTIK ERROR] Command failed on {self.host}:\n" + "\n".join(logs),
                    }
            except Exception as e:
                return {"success": False, "log": f"[MIKROTIK SSH ERROR] {e}"}

        return {"success": True, "log": f"[MIKROTIK] Applied configuration on {self.host}:\n" + "\n".join(logs)}

    def verify_configuration(self) -> dict:
        if not self.connected or not self.client:
            return {"reachable": False}
        try:
            _, stdout, _ = self.client.exec_command("/interface print count-only", timeout=6)
            count = stdout.read().decode("utf-8", errors="replace").strip()
            return {"reachable": True, "interface_count": count}
        except Exception:
            return {"reachable": True}

    def disconnect(self) -> None:
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None
        self.connected = False