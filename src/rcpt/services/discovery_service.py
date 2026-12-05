import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from rcpt.adapters.serial.console_adapter import SerialConsoleAdapter


class DiscoveryService:
    """Concurrent subnet & serial port scanner for auto-detecting newly connected routers."""

    @staticmethod
    def get_local_subnets() -> list[str]:
        subnets: set[str] = set()
        try:
            hostname = socket.gethostname()
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = info[4][0]
                if not ip.startswith("127.") and not ip.startswith("169.254."):
                    net = ipaddress.IPv4Network(f"{ip}/24", strict=False)
                    subnets.add(str(net))
        except Exception:
            pass

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                primary_ip = s.getsockname()[0]
                if not primary_ip.startswith("127."):
                    subnets.add(str(ipaddress.IPv4Network(f"{primary_ip}/24", strict=False)))
        except Exception:
            pass

        return sorted(subnets) if subnets else ["192.168.1.0/24"]

    # Ports that only a particular platform normally exposes (probed only on hosts that answered on 22/23/830).
    FINGERPRINT_PORTS: dict[int, str] = {
        8291: "mikrotik_ros",   # Winbox
        8728: "mikrotik_ros",   # RouterOS API
        8729: "mikrotik_ros",   # RouterOS API-SSL
        2601: "frr",            # zebra vty
        2604: "frr",            # ospfd vty
        2605: "frr",            # bgpd vty
        6030: "arista_eos",     # Arista gNMI / OpenConfig
    }

    @staticmethod
    def _infer_vendor_from_banner(banner: str) -> str:
        """Backwards-compatible helper: vendor guess from the SSH banner alone."""
        return DiscoveryService.infer_vendor(banner, [22])[0] or "cisco_ios"

    @classmethod
    def infer_vendor(cls, banner: str, open_ports: list[int]) -> tuple[str | None, str]:
        """Best vendor guess from the SSH banner and the open ports, with the reason. (None, reason) when unknown."""
        b = (banner or "").lower()
        # 1. The SSH software names itself.
        if "rosssh" in b or "mikrotik" in b or "routeros" in b:
            return "mikrotik_ros", "SSH banner is RouterOS (ROSSSH)"
        if "cisco" in b:
            return "cisco_ios", "SSH banner is Cisco"
        if "junos" in b or "juniper" in b:
            return "juniper_junos", "SSH banner is Junos"
        if "arista" in b:
            return "arista_eos", "SSH banner is Arista"
        if "frr" in b or "quagga" in b:
            return "frr", "SSH banner mentions FRR"
        # 2. Platform-specific management ports.
        for port, vendor in cls.FINGERPRINT_PORTS.items():
            if port in open_ports:
                return vendor, f"port {port} is open"
        if 830 in open_ports:
            return "juniper_junos", "NETCONF port 830 is open"
        # 3. A stock Linux SSH server (OpenSSH / Dropbear) with no vendor markers: an FRR / Linux router.
        if "openssh" in b or "dropbear" in b:
            return "frr", "Linux SSH server (OpenSSH/Dropbear), no vendor markers"
        # 4. Telnet only, no SSH: typically an older Cisco IOS image.
        if open_ports == [23]:
            return "cisco_ios", "telnet only (classic IOS)"
        return None, "no recognisable banner or ports"

    @staticmethod
    def _port_open(ip: str, port: int, timeout: float, read_banner: bool = False) -> tuple[bool, str]:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                if sock.connect_ex((ip, port)) != 0:
                    return False, ""
                banner = ""
                if read_banner:
                    try:
                        sock.settimeout(max(timeout, 1.5))
                        banner = sock.recv(256).decode("utf-8", errors="replace").strip()
                    except Exception:
                        pass
                return True, banner
        except Exception:
            return False, ""

    @classmethod
    def probe_host(cls, ip: str, ports: tuple[int, ...] = (22, 23, 830), timeout: float = 0.85) -> dict | None:
        open_ports: list[int] = []
        banner = ""

        for port in ports:
            ok, text = cls._port_open(ip, port, timeout, read_banner=(port == 22))
            if ok:
                open_ports.append(port)
                if text and not banner:
                    banner = text

        if not open_ports:
            return None

        # Only hosts that answered get the (short) fingerprint probes, so scanning empty addresses stays fast.
        for port in cls.FINGERPRINT_PORTS:
            if port not in open_ports and cls._port_open(ip, port, min(timeout, 0.4))[0]:
                open_ports.append(port)

        vendor, reason = cls.infer_vendor(banner, open_ports)
        return {
            "ip_address": ip,
            "hostname": f"router-{ip.replace('.', '-')}",
            "open_ports": sorted(open_ports),
            "ssh_ready": 22 in open_ports,
            "banner": banner or "Open management port",
            "inferred_vendor": vendor or "unknown",
            "vendor_reason": reason,
            "transport": "ssh" if 22 in open_ports else "telnet",
        }

    @classmethod
    def scan_subnet(cls, cidr: str | None = None, max_workers: int = 48) -> list[dict]:
        target_cidr = cidr or cls.get_local_subnets()[0]
        network = ipaddress.IPv4Network(target_cidr, strict=False)
        hosts = [str(h) for h in network.hosts()]

        discovered: list[dict] = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(cls.probe_host, ip): ip for ip in hosts}
            for future in as_completed(futures):
                try:
                    result = future.result()
                    if result:
                        discovered.append(result)
                except Exception:
                    continue

        discovered.sort(key=lambda d: ipaddress.IPv4Address(d["ip_address"]))
        return discovered

    @staticmethod
    def scan_serial_ports() -> list[dict]:
        try:
            return SerialConsoleAdapter.list_available_ports()
        except Exception:
            return []