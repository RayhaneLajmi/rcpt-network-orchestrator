from rcpt.adapters.base import RouterAdapter
from rcpt.adapters.platform.cisco_ios import CiscoIOSAdapter
from rcpt.adapters.platform.juniper_junos import JuniperJunOSAdapter
from rcpt.adapters.platform.mikrotik_ros import MikroTikROSAdapter
from rcpt.adapters.serial.console_adapter import SerialConsoleAdapter
from rcpt.adapters.virtual.frr_adapter import FRRVirtualAdapter


class AdapterFactory:
    """Resolves the proper hardware/virtual RouterAdapter by vendor or transport."""

    SUPPORTED_VENDORS = {
        "cisco_ios", "cisco", "ios", "ios-xe",
        "arista_eos", "arista",
        "juniper_junos", "juniper", "junos",
        "mikrotik_ros", "mikrotik", "routeros",
        "frr", "frrouting",
    }

    @staticmethod
    def get_adapter(vendor: str, transport: str = "ssh", simulate: bool = False) -> RouterAdapter:
        if (transport or "").lower() == "serial":
            return SerialConsoleAdapter()

        key = (vendor or "").strip().lower()
        if key in ("cisco_ios", "cisco", "ios", "ios-xe", "arista_eos", "arista"):
            return CiscoIOSAdapter()
        if key in ("juniper_junos", "juniper", "junos"):
            return JuniperJunOSAdapter()
        if key in ("mikrotik_ros", "mikrotik", "routeros"):
            return MikroTikROSAdapter()
        if key in ("frr", "frrouting"):
            return FRRVirtualAdapter(simulate=simulate)

        raise ValueError(
            f"Unsupported router vendor '{vendor}'. Supported vendors: "
            "cisco_ios, arista_eos, juniper_junos, mikrotik_ros, frr."
        )