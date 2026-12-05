import time
import socket
import subprocess
import platform
from concurrent.futures import ThreadPoolExecutor
try:  # PySide6 is only needed by the legacy Qt desktop UI, not by the web server
    from PySide6.QtCore import QThread, Signal
except ImportError:  # pragma: no cover
    QThread = object  # type: ignore[assignment,misc]

    def Signal(*_args, **_kwargs):  # type: ignore[no-redef]
        return None
from rcpt.services.device_service import DeviceService
from rcpt.adapters.serial.console_adapter import SerialConsoleAdapter


class PingService:
    @staticmethod
    def tcp_port_open(host: str, port: int = 22, timeout: float = 0.8) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    @classmethod
    def probe_device(cls, device_id: int, ip_address: str, ssh_port: int = 22) -> dict:
        target = (ip_address or "").strip()
        if target.upper().startswith("COM") or target.startswith("/dev/tty") or target.startswith("/dev/cu."):
            available = {p["port"].upper() for p in SerialConsoleAdapter.list_available_ports()}
            is_up = target.upper() in available
            return {
                "device_id": device_id,
                "is_online": is_up,
                "ssh_ready": is_up,
                "icmp_ok": False,
                "detail": "SERIAL READY" if is_up else "SERIAL DISCONNECTED",
            }

        ssh_ready = cls.tcp_port_open(target, port=ssh_port, timeout=0.8)

        is_win = platform.system().lower() == "windows"
        command = ["ping", "-n", "1", "-w", "1000", target] if is_win else ["ping", "-c", "1", "-W", "1", target]
        kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if is_win:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        try:
            res = subprocess.run(command, **kwargs)
            icmp_ok = res.returncode == 0
        except Exception:
            icmp_ok = False

        is_online = ssh_ready or icmp_ok
        if ssh_ready:
            detail = "ONLINE (SSH Ready)"
        elif icmp_ok:
            detail = "ONLINE (ICMP Only)"
        else:
            detail = "OFFLINE"

        return {
            "device_id": device_id,
            "is_online": is_online,
            "ssh_ready": ssh_ready,
            "icmp_ok": icmp_ok,
            "detail": detail,
        }

    @classmethod
    def ping_single_host(cls, device_id: int, ip_address: str) -> tuple[int, bool]:
        probe = cls.probe_device(device_id, ip_address)
        return device_id, probe["is_online"]

    @classmethod
    def check_all_devices_concurrently(cls, max_workers: int = 10) -> list[tuple[int, bool]]:
        devices = DeviceService.get_all_devices()
        results: list[tuple[int, bool]] = []
        if not devices:
            return results

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(cls.ping_single_host, d.id, d.ip_address) for d in devices]
            for future in futures:
                dev_id, is_online = future.result()
                DeviceService.update_online_status(dev_id, is_online)
                results.append((dev_id, is_online))

        return results


class PingWorker(QThread):
    finished_signal = Signal(list)
    ping_completed = Signal(list)
    status_updated = Signal(int, bool)

    def __init__(self, interval_seconds: int = 5, parent=None):
        super().__init__(parent)
        self.interval_seconds = interval_seconds
        self._is_running = True

    def run(self):
        while self._is_running:
            results = PingService.check_all_devices_concurrently()
            self.finished_signal.emit(results)
            self.ping_completed.emit(results)
            for dev_id, is_online in results:
                self.status_updated.emit(dev_id, is_online)

            for _ in range(self.interval_seconds * 2):
                if not self._is_running:
                    break
                time.sleep(0.5)

    def stop(self):
        self._is_running = False
        self.wait()