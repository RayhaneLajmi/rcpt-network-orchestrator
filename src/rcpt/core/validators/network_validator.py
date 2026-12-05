import ipaddress
import re


class NetworkValidator:
    """Validates hostnames, IPv4 addresses/subnets, VLAN IDs, and CLI payloads before push."""

    HOSTNAME_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$")

    @classmethod
    def validate_hostname(cls, hostname: str) -> tuple[bool, str]:
        if not hostname or not cls.HOSTNAME_RE.match(hostname.strip()):
            return False, f"Invalid RFC-1123 hostname: '{hostname}'"
        return True, ""

    @staticmethod
    def validate_ipv4_and_mask(ip_str: str, mask_str: str) -> tuple[bool, int, str]:
        try:
            iface = ipaddress.IPv4Interface(f"{ip_str.strip()}/{mask_str.strip()}")
            if iface.ip.is_multicast or iface.ip.is_unspecified:
                return False, 24, f"Address {ip_str} cannot be multicast or 0.0.0.0"
            return True, iface.network.prefixlen, ""
        except Exception as e:
            return False, 24, f"Invalid IPv4/Mask ({ip_str}/{mask_str}): {e}"

    @staticmethod
    def validate_vlan(vlan_id: int) -> tuple[bool, str]:
        if not isinstance(vlan_id, int) or not (1 <= vlan_id <= 4094):
            return False, f"VLAN ID {vlan_id} out of valid range (1-4094)."
        return True, ""

    @classmethod
    def validate_deployment_context(cls, context: dict) -> tuple[bool, list[str]]:
        errors: list[str] = []
        if "hostname" in context:
            ok, err = cls.validate_hostname(str(context["hostname"]))
            if not ok:
                errors.append(err)
        if "ip_address" in context and "netmask" in context:
            ok, _, err = cls.validate_ipv4_and_mask(str(context["ip_address"]), str(context["netmask"]))
            if not ok:
                errors.append(err)
        if "vlan_id" in context:
            try:
                ok, err = cls.validate_vlan(int(context["vlan_id"]))
                if not ok:
                    errors.append(err)
            except (TypeError, ValueError):
                errors.append(f"Invalid VLAN ID: {context.get('vlan_id')}")
        return len(errors) == 0, errors