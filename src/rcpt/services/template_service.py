import ipaddress
from jinja2 import Template

CISCO_IOS_INTERFACE = """
hostname {{ hostname }}
!
interface {{ interface_name }}
 description {{ description }}
 ip address {{ ip_address }} {{ netmask }}
 no shutdown
!
vlan {{ vlan_id }}
 name {{ vlan_name }}
!
end
"""

FRR_INTERFACE = """
hostname {{ hostname }}
!
interface {{ interface_name }}.{{ vlan_id }}
 description {{ description }}
 ip address {{ ip_address }}/{{ cidr }}
 no shutdown
!
end
"""

JUNIPER_JUNOS_INTERFACE = """
set system host-name {{ hostname }}
set interfaces {{ interface_name }} description "{{ description }}"
set interfaces {{ interface_name }} unit 0 family inet address {{ ip_address }}/{{ cidr }}
set vlans {{ vlan_name }} vlan-id {{ vlan_id }}
"""

MIKROTIK_ROS_INTERFACE = """
/system identity set name="{{ hostname }}"
/interface vlan add name="{{ vlan_name }}" vlan-id={{ vlan_id }} interface={{ interface_name }} comment="{{ description }}"
/ip address add address={{ ip_address }}/{{ cidr }} interface="{{ vlan_name }}" comment="{{ description }}"
"""

CISCO_IOS_OSPF = """
router ospf {{ ospf_process_id | default(1) }}
 router-id {{ router_id | default(ip_address) }}
 network {{ network_address }} {{ wildcard_mask }} area {{ ospf_area | default(0) }}
!
interface {{ interface_name }}
 ip ospf {{ ospf_process_id | default(1) }} area {{ ospf_area | default(0) }}
!
end
"""

JUNIPER_JUNOS_OSPF = """
set routing-options router-id {{ router_id | default(ip_address) }}
set protocols ospf area 0.0.0.{{ ospf_area | default(0) }} interface {{ interface_name }}
"""

MIKROTIK_ROS_OSPF = """
/routing ospf instance add name=default-v2 version=2 router-id={{ router_id | default(ip_address) }}
/routing ospf area add name=backbone area-id=0.0.0.{{ ospf_area | default(0) }} instance=default-v2
/routing ospf interface-template add area=backbone interfaces={{ interface_name }}
"""

CISCO_IOS_BGP = """
router bgp {{ local_asn }}
 bgp router-id {{ router_id | default(ip_address) }}
 neighbor {{ neighbor_ip }} remote-as {{ remote_asn }}
 neighbor {{ neighbor_ip }} update-source {{ interface_name }}
!
end
"""

JUNIPER_JUNOS_BGP = """
set routing-options router-id {{ router_id | default(ip_address) }}
set routing-options autonomous-system {{ local_asn }}
set protocols bgp group EXTERNAL type external
set protocols bgp group EXTERNAL neighbor {{ neighbor_ip }} peer-as {{ remote_asn }}
"""

MIKROTIK_ROS_BGP = """
/routing bgp connection add name="ebgp-{{ remote_asn }}" as={{ local_asn }} remote.address={{ neighbor_ip }} remote.as={{ remote_asn }} local.role=ebgp
"""


class TemplateService:
    TEMPLATES = {
        "interface": {
            "cisco_ios": CISCO_IOS_INTERFACE,
            "arista_eos": CISCO_IOS_INTERFACE,
            "frr": FRR_INTERFACE,
            "juniper_junos": JUNIPER_JUNOS_INTERFACE,
            "mikrotik_ros": MIKROTIK_ROS_INTERFACE,
        },
        "ospf": {
            "cisco_ios": CISCO_IOS_OSPF,
            "arista_eos": CISCO_IOS_OSPF,
            "frr": CISCO_IOS_OSPF,
            "juniper_junos": JUNIPER_JUNOS_OSPF,
            "mikrotik_ros": MIKROTIK_ROS_OSPF,
        },
        "bgp": {
            "cisco_ios": CISCO_IOS_BGP,
            "arista_eos": CISCO_IOS_BGP,
            "frr": CISCO_IOS_BGP,
            "juniper_junos": JUNIPER_JUNOS_BGP,
            "mikrotik_ros": MIKROTIK_ROS_BGP,
        },
    }

    VENDOR_ALIASES = {
        "cisco": "cisco_ios",
        "ios": "cisco_ios",
        "ios-xe": "cisco_ios",
        "cisco_ios": "cisco_ios",
        "arista": "arista_eos",
        "arista_eos": "arista_eos",
        "juniper": "juniper_junos",
        "junos": "juniper_junos",
        "juniper_junos": "juniper_junos",
        "mikrotik": "mikrotik_ros",
        "routeros": "mikrotik_ros",
        "mikrotik_ros": "mikrotik_ros",
        "frr": "frr",
        "frrouting": "frr",
    }

    @staticmethod
    def validate_and_parse_network(ip_str: str, mask_str: str) -> tuple[bool, int, str]:
        try:
            iface = ipaddress.IPv4Interface(f"{ip_str}/{mask_str}")
            return True, iface.network.prefixlen, ""
        except Exception as e:
            return False, 24, f"Invalid IPv4/Subnet pair ({ip_str} / {mask_str}): {e}"

    @staticmethod
    def render_config(vendor: str, context: dict, template_type: str = "interface") -> str:
        t_key = (template_type or "interface").strip().lower()
        if t_key not in TemplateService.TEMPLATES:
            raise ValueError(f"Unsupported template type '{template_type}'.")

        v_norm = TemplateService.VENDOR_ALIASES.get((vendor or "").strip().lower())
        if not v_norm or v_norm not in TemplateService.TEMPLATES[t_key]:
            raise ValueError(f"Unsupported vendor '{vendor}' for template '{template_type}'.")

        enriched = dict(context)
        if "ip_address" in enriched and "netmask" in enriched:
            ok, cidr, err = TemplateService.validate_and_parse_network(
                str(enriched["ip_address"]), str(enriched["netmask"])
            )
            if not ok:
                raise ValueError(err)
            net = ipaddress.IPv4Interface(f"{enriched['ip_address']}/{enriched['netmask']}").network
            enriched.setdefault("cidr", cidr)
            enriched.setdefault("network_address", str(net.network_address))
            enriched.setdefault("wildcard_mask", str(net.hostmask))

        if t_key == "bgp":
            for req in ("local_asn", "remote_asn", "neighbor_ip"):
                if not enriched.get(req):
                    raise ValueError(f"BGP template requires '{req}'.")

        raw_template = TemplateService.TEMPLATES[t_key][v_norm]
        return Template(raw_template).render(**enriched).strip()