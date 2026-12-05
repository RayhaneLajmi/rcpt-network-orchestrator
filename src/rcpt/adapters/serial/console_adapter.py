import time
from rcpt.adapters.base import RouterAdapter


class SerialConsoleAdapter(RouterAdapter):
    """USB-to-RJ45 Serial Console adapter for zero-touch provisioning of unconfigured routers."""

    def __init__(self, baudrate: int = 9600):
        self.baudrate = baudrate
        self.ser = None
        self.port_name: str | None = None
        self.connected: bool = False

    @staticmethod
    def list_available_ports() -> list[dict]:
        try:
            import serial.tools.list_ports
            return [
                {"port": p.device, "description": p.description, "hwid": p.hwid}
                for p in serial.tools.list_ports.comports()
            ]
        except ImportError:
            return []

    def connect(self, host: str, username: str = "", password: str = "", port: int = 9600) -> bool:
        """`host` is the COM port name (e.g., 'COM3'); `port` overrides baudrate if > 100."""
        self.port_name = host
        baud = port if port > 100 else self.baudrate
        try:
            import serial
            self.ser = serial.Serial(port=host, baudrate=baud, timeout=2)
            time.sleep(0.5)
            # Wake console and decline initial configuration dialog if prompted
            self.ser.write(b"\r\nno\r\n\r\n")
            time.sleep(1.0)
            self.connected = self.ser.is_open
            return self.connected
        except Exception as exc:
            self.connected = False
            self.ser = None
            self.last_error = f"Could not open serial port {host}: {exc}"
            return False

    def _send_and_read(self, lines: list[str], wait_sec: float = 1.0) -> str:
        if not self.connected or not self.ser:
            return ""
        for line in lines:
            self.ser.write((line + "\r\n").encode("utf-8"))
            time.sleep(0.2)
        time.sleep(wait_sec)
        data = self.ser.read_all() or b""
        return data.decode("utf-8", errors="replace")

    def get_configuration(self) -> str:
        if not self.connected:
            return ""
        return self._send_and_read(["enable", "terminal length 0", "show running-config"], wait_sec=2.0)

    def deploy_configuration(self, config_text: str) -> dict:
        if not self.connected or not self.ser:
            return {"success": False, "log": "[SERIAL] Console port not connected."}
        cmds = ["enable", "configure terminal"]
        cmds.extend(line.strip() for line in config_text.splitlines() if line.strip() and not line.strip().startswith("!"))
        cmds.extend(["end", "write memory"])
        output = self._send_and_read(cmds, wait_sec=1.5)
        if "% Invalid input" in output:
            return {"success": False, "log": f"[SERIAL ERROR] Invalid command on {self.port_name}:\n{output}"}
        return {"success": True, "log": f"[SERIAL] Bootstrapped router over {self.port_name}.\n{output}"}

    def verify_configuration(self) -> dict:
        if not self.connected:
            return {"console_connected": False}
        out = self._send_and_read(["show ip interface brief"], wait_sec=1.0)
        return {"console_connected": True, "port": self.port_name, "summary": out.strip()[:300]}

    def disconnect(self) -> None:
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None
        self.connected = False