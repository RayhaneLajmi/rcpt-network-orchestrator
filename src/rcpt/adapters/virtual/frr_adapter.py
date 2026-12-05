from rcpt.security.ssh_keys import configure_ssh_client
from rcpt.adapters.base import RouterAdapter


class FRRVirtualAdapter(RouterAdapter):

    def __init__(self, simulate: bool = False):
        self.simulate = simulate
        self.connected = False
        self.host = None
        self.client = None
        self.last_error = ""

    def connect(self, host: str, username: str, password: str, port: int = 22) -> bool:
        self.host = host
        self.last_error = ""

        if self.simulate:
            self.connected = True
            return True

        try:
            import paramiko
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
            return False

    def get_configuration(self) -> str:
        if not self.connected:
            return ""
        if self.simulate:
            return "frr version 8.5\nhostname frr-lab-router\ninterface eth0\n ip address 192.0.2.1/30\n!"

        stdin, stdout, stderr = self.client.exec_command("vtysh -c 'show running-config'", timeout=10)
        output = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        if err and not output:
            raise RuntimeError(f"FRR configuration capture failed: {err}")
        return output

    def deploy_configuration(self, config_text: str) -> dict:
        if not self.connected:
            return {"success": False, "log": f"Adapter not connected ({self.last_error or 'no active session'})."}

        if self.simulate:
            if "vtysh" in config_text or "interface" in config_text or "hostname" in config_text:
                return {
                    "success": True,
                    "log": f"[FRR SIMULATED] Config validated for {self.host} (0 errors)."
                }
            return {"success": False, "log": "[FRR SIMULATED] Syntax check failed."}

        commands = [line.strip() for line in config_text.splitlines() if line.strip() and not line.strip().startswith("!")]
        if not commands:
            return {"success": False, "log": "[FRR ADAPTER] Empty configuration payload."}

        vty_args = " ".join(f'-c "{cmd}"' for cmd in ["configure terminal", *commands, "end", "write memory"])
        stdin, stdout, stderr = self.client.exec_command(f"vtysh {vty_args}", timeout=15)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        combined = "\n".join(part for part in [out, err] if part)

        if exit_code != 0 or "% Unknown command" in combined or "% Invalid" in combined:
            return {"success": False, "log": f"[FRR ADAPTER] Deployment rejected:\n{combined}"}

        return {
            "success": True,
            "log": f"[FRR ADAPTER] Config applied to {self.host}.\n{combined}".strip()
        }

    def verify_configuration(self) -> dict:
        if not self.connected:
            return {"reachable": False, "error": "Adapter not connected."}
        if self.simulate:
            return {"reachable": True, "simulated": True, "ping": "OK", "routes_active": True, "vlan_status": "UP"}

        stdin, stdout, stderr = self.client.exec_command("vtysh -c 'show ip route summary'", timeout=10)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace").strip()
        return {
            "reachable": exit_code == 0,
            "simulated": False,
            "route_summary": out,
        }

    def disconnect(self) -> None:
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.connected = False