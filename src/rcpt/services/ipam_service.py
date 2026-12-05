import ipaddress
import re
from rcpt.database.connection import SessionLocal
from rcpt.core.models.entities import ServiceOrder, Device


class IPAMConflictError(ValueError):
    """Raised when a proposed IP, subnet, interface, or VLAN conflicts with existing allocations."""


class IPAMService:
    BASE_SUBNET_POOL = "172.16.100.0/24"
    DEFAULT_MASK = "255.255.255.0"
    # A ticket keeps its IP and VLAN reserved until it is cancelled or rolled back. "Failed" stays reserved:
    # the ticket is usually retried, and a failed push can leave part of the config on the router.
    RELEASED_STATUSES = {"Cancelled", "Rolled Back"}

    @staticmethod
    def holds_reservation(order: ServiceOrder) -> bool:
        return (order.status or "Pending") not in IPAMService.RELEASED_STATUSES

    @staticmethod
    def _norm_ip(value) -> str:
        try:
            return str(ipaddress.ip_address(str(value).strip()))
        except ValueError:
            return str(value).strip()

    _IP_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
    _VLAN_RES = (
        re.compile(r"^\s*vlan\s+(\d[\d,\-\s]*)$", re.I | re.M),                 # Cisco/Arista "vlan 10" / "vlan 10-20,30"
        re.compile(r"\binterface\s+vlan\s*(\d+)", re.I),                        # interface Vlan101
        re.compile(r"\bencapsulation\s+dot1q\s+(\d+)", re.I),                   # sub-interfaces
        re.compile(r"\bswitchport\s+(?:access|voice)\s+vlan\s+(\d+)", re.I),
        re.compile(r"\ballowed\s+vlan\s+(?:add\s+)?(\d[\d,\-]*)", re.I),        # trunk allowed lists
        re.compile(r"\bvlan-id[=\s]+(\d+)", re.I),                              # MikroTik vlan-id=101, Junos vlan-id 101
        re.compile(r"\b[a-z][\w/-]*\d\.(\d{1,4})\b", re.I),                     # Linux/FRR eth1.101, ge-0/0/1.101
    )

    @staticmethod
    def _expand_vlans(text: str) -> set[int]:
        out: set[int] = set()
        for part in re.split(r"[,\s]+", text.strip()):
            if not part:
                continue
            if "-" in part:
                a, _, b = part.partition("-")
                if a.isdigit() and b.isdigit() and int(a) <= int(b):
                    out.update(v for v in range(int(a), min(int(b), 4094) + 1) if v >= 1)
            elif part.isdigit() and 1 <= int(part) <= 4094:
                out.add(int(part))
        return out

    @staticmethod
    def parse_running_config(text: str) -> tuple[set[str], set[int]]:
        """IPv4 addresses and VLAN IDs already present in a router's running configuration."""
        text = text or ""
        ips = {m.group(1) for m in IPAMService._IP_RE.finditer(text)}
        vlans: set[int] = set()
        for rx in IPAMService._VLAN_RES:
            for m in rx.finditer(text):
                vlans |= IPAMService._expand_vlans(m.group(1))
        return ips, vlans

    @staticmethod
    def allocate(
        pool_cidr: str | None = None,
        device_id: int | None = None,
        exclude_order_id: int | None = None,
        extra_used_ips: set[str] | None = None,
        extra_used_vlans: set[int] | None = None,
        is_ip_live=None,
        max_live_checks: int = 8,
    ) -> dict:
        """
        Next free host IP and VLAN, skipping everything known to be taken: tickets and devices in the database,
        plus (optionally) values found in the router's running config and IPs that answer on the network.
        Returns {"target_ip", "subnet_mask", "vlan_id", "skipped": [reasons]}.
        Raises RuntimeError if the IPv4 host pool or VLAN range is exhausted.
        """
        cidr = pool_cidr or IPAMService.BASE_SUBNET_POOL
        network = ipaddress.IPv4Network(cidr, strict=False)
        netmask = str(network.netmask)

        with SessionLocal() as db:
            orders = db.query(ServiceOrder).all()
            devices = db.query(Device).all()

        db_ips: set[str] = {IPAMService._norm_ip(d.ip_address) for d in devices if d.ip_address}
        db_vlans: set[int] = set()
        # VLAN IDs are unique across every ticket (not per router), so each service gets its own VLAN.
        for o in orders:
            if exclude_order_id is not None and o.id == exclude_order_id:
                continue
            if not IPAMService.holds_reservation(o):
                continue
            if o.target_ip:
                db_ips.add(IPAMService._norm_ip(o.target_ip))
            if o.vlan_id is not None:
                db_vlans.add(int(o.vlan_id))

        router_ips = {IPAMService._norm_ip(i) for i in (extra_used_ips or set())} - db_ips
        router_vlans = set(extra_used_vlans or set()) - db_vlans
        skipped: list[str] = []

        next_vlan: int | None = None
        for candidate_vlan in range(100, 4095):
            if candidate_vlan in db_vlans:
                continue
            if candidate_vlan in router_vlans:
                skipped.append(f"VLAN {candidate_vlan} (already on the router)")
                continue
            next_vlan = candidate_vlan
            break
        if next_vlan is None:
            raise RuntimeError("IPAM VLAN pool (100-4094) is completely exhausted.")

        next_ip: str | None = None
        live_checks = 0
        for host in network.hosts():
            ip_str = str(host)
            if ip_str in db_ips:
                continue
            if ip_str in router_ips:
                skipped.append(f"{ip_str} (already on the router)")
                continue
            if is_ip_live is not None and live_checks < max_live_checks:
                live_checks += 1
                try:
                    live = bool(is_ip_live(ip_str))
                except Exception:
                    live = False
                if live:
                    skipped.append(f"{ip_str} (answers on the network)")
                    continue
            next_ip = ip_str
            break
        if next_ip is None:
            raise RuntimeError(f"IPAM subnet pool {network.with_prefixlen} is exhausted; no free host IPs remain.")

        return {"target_ip": next_ip, "subnet_mask": netmask, "vlan_id": next_vlan, "skipped": skipped}

    @staticmethod
    def allocate_next_subnet_and_vlan(
        pool_cidr: str | None = None,
        device_id: int | None = None,
        exclude_order_id: int | None = None,
    ) -> tuple[str, str, int]:
        """Database-only allocation (kept for callers that want the plain tuple)."""
        r = IPAMService.allocate(pool_cidr=pool_cidr, device_id=device_id, exclude_order_id=exclude_order_id)
        return r["target_ip"], r["subnet_mask"], r["vlan_id"]

    @staticmethod
    def validate_deployment_conflicts(
        target_ip: str,
        subnet_mask: str,
        vlan_id: int,
        interface_name: str,
        device_id: int | None = None,
        order_id: int | None = None,
        running_config: str = "",
    ) -> tuple[bool, str]:
        """
        Validates that target_ip, subnet_mask, vlan_id, and interface_name do not conflict
        with other active tickets, registered devices, or the target router's live running config.
        """
        try:
            iface = ipaddress.IPv4Interface(f"{target_ip.strip()}/{subnet_mask.strip()}")
        except Exception as exc:
            return False, f"Invalid IPv4 address/mask ({target_ip}/{subnet_mask}): {exc}"

        if iface.network.prefixlen < 31 and iface.ip in (iface.network.network_address, iface.network.broadcast_address):
            return False, f"IP {target_ip} is the network or broadcast address for {iface.network.with_prefixlen}."

        norm_ip = str(iface.ip)
        norm_iface = (interface_name or "").strip().lower()

        with SessionLocal() as db:
            devices = db.query(Device).all()
            orders = db.query(ServiceOrder).all()

        for dev in devices:
            if dev.ip_address and IPAMService._norm_ip(dev.ip_address) == norm_ip and dev.id != device_id:
                return False, f"IP conflict: {norm_ip} is already assigned to registered device '{dev.hostname}'."

        for other in orders:
            if order_id is not None and other.id == order_id:
                continue
            if not IPAMService.holds_reservation(other):
                continue

            if other.target_ip and IPAMService._norm_ip(other.target_ip) == norm_ip:
                return False, (
                    f"IP conflict: {norm_ip} is already allocated to Ticket #{other.id} "
                    f"('{other.title}', status: {other.status})."
                )

            if other.vlan_id is not None and int(other.vlan_id) == int(vlan_id):
                return False, (
                    f"VLAN conflict: VLAN {vlan_id} is already allocated to "
                    f"Ticket #{other.id} ('{other.title}', status: {other.status})."
                )

            if device_id is not None and other.device_id == device_id:
                if other.interface_name and other.interface_name.strip().lower() == norm_iface:
                    return False, (
                        f"Interface conflict on target device: '{interface_name}' is already allocated to "
                        f"Ticket #{other.id} ('{other.title}')."
                    )

        if running_config and not running_config.lstrip().startswith("!"):
            ip_pattern = re.compile(rf"(?<![0-9.]){re.escape(norm_ip)}(?![0-9.])")
            if ip_pattern.search(running_config):
                return False, (
                    f"Live router conflict: {norm_ip} is already present in the target device's running configuration."
                )

        return True, ""