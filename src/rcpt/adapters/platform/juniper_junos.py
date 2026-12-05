from rcpt.security.ssh_keys import configure_ssh_client
import time
import paramiko
from rcpt.adapters.base import RouterAdapter


class JuniperJunOSAdapter(RouterAdapter):
    """Real SSH CLI driver for Juniper JunOS devices with commit check + commit."""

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

    def _run_shell_commands(self, commands: list[str], wait_sec: float = 1.2) -> str:
        if not self.connected or not self.client:
            return ""
        shell = self.client.invoke_shell()
        time.sleep(0.4)
        if shell.recv_ready():
            shell.recv(65535)

        for cmd in commands:
            shell.send(cmd + "\n")
            time.sleep(0.2)

        time.sleep(wait_sec)
        chunks = []
        while shell.recv_ready():
            chunks.append(shell.recv(65535).decode("utf-8", errors="replace"))
            time.sleep(0.1)
        shell.close()
        return "".join(chunks)

    def get_configuration(self) -> str:
        if not self.connected or not self.client:
            return ""
        try:
            _, stdout, _ = self.client.exec_command("show configuration | display set | no-more", timeout=10)
            out = stdout.read().decode("utf-8", errors="replace").strip()
            if out:
                return out
        except Exception:
            pass
        return self._run_shell_commands(["cli", "show configuration | display set | no-more"], wait_sec=1.5)

    def deploy_configuration(self, config_text: str) -> dict:
        if not self.connected or not self.client:
            return {"success": False, "log": "[JUNOS] Not connected to target device."}

        payload = ["cli", "configure"]
        for line in config_text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                payload.append(stripped)
        payload.extend(["commit check", "commit and-quit"])

        output = self._run_shell_commands(payload, wait_sec=2.0)
        if "error:" in output.lower() or "commit check failed" in output.lower():
            self._run_shell_commands(["cli", "configure", "rollback 0", "exit"], wait_sec=0.8)
            return {
                "success": False,
                "log": f"[JUNOS ERROR] Commit check failed; rolled back candidate config:\n{output}",
            }

        return {
            "success": True,
            "log": f"[JUNOS] Configuration committed cleanly on {self.host}.\n{output}",
        }

    def verify_configuration(self) -> dict:
        if not self.connected or not self.client:
            return {"reachable": False}
        out = self._run_shell_commands(["cli", "show interfaces terse | no-more"], wait_sec=1.2)
        return {"reachable": True, "raw_summary": out.strip()[:400]}

    def disconnect(self) -> None:
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None
        self.connected = False