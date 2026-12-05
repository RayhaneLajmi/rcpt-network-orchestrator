from rcpt.security.ssh_keys import configure_ssh_client
import time
import paramiko
from rcpt.adapters.base import RouterAdapter


class CiscoIOSAdapter(RouterAdapter):
    """Real SSH CLI driver for Cisco IOS, IOS-XE, and Arista EOS devices."""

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

    def _run_shell_commands(self, commands: list[str], wait_sec: float = 0.8) -> str:
        if not self.connected or not self.client:
            return ""
        shell = self.client.invoke_shell()
        time.sleep(0.3)
        if shell.recv_ready():
            shell.recv(65535)

        for cmd in commands:
            shell.send(cmd + "\n")
            time.sleep(0.15)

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
            _, stdout, _ = self.client.exec_command("show running-config", timeout=10)
            out = stdout.read().decode("utf-8", errors="replace").strip()
            if out:
                return out
        except Exception:
            pass
        return self._run_shell_commands(["terminal length 0", "show running-config"], wait_sec=1.5)

    def deploy_configuration(self, config_text: str) -> dict:
        if not self.connected or not self.client:
            return {"success": False, "log": "[CISCO IOS] Not connected to target device."}

        payload = ["terminal length 0", "configure terminal"]
        for line in config_text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("!"):
                payload.append(stripped)
        payload.extend(["end", "write memory"])

        output = self._run_shell_commands(payload, wait_sec=1.2)
        error_markers = ("% Invalid input", "% Incomplete command", "% Ambiguous command", "% Bad IP address")
        for marker in error_markers:
            if marker in output:
                return {
                    "success": False,
                    "log": f"[CISCO IOS ERROR] CLI rejected configuration ({marker}):\n{output}",
                }

        return {
            "success": True,
            "log": f"[CISCO IOS] Configuration committed and saved on {self.host}.\n{output}",
        }

    def verify_configuration(self) -> dict:
        if not self.connected or not self.client:
            return {"reachable": False, "interfaces": "UNKNOWN"}
        out = self._run_shell_commands(["terminal length 0", "show ip interface brief"], wait_sec=1.0)
        up_count = out.lower().count("up                    up")
        return {
            "reachable": True,
            "interfaces_up": up_count,
            "raw_summary": out.strip()[:400],
        }

    def disconnect(self) -> None:
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None
        self.connected = False