class TemplateEngine:

    @staticmethod
    def render_config(hostname: str, ip_address: str, vendor: str) -> str:
        if vendor.lower() == "cisco":
            return f"!\nhostname {hostname}\n!\ninterface GigabitEthernet0/0\n ip address {ip_address} 255.255.255.0\n no shutdown\n!\nend"
        
        elif vendor.lower() == "mikrotik":
            return f"/system identity set name=\"{hostname}\"\n/ip address add address={ip_address}/24 interface=ether1"
        
        elif vendor.lower() == "vyos" or vendor.lower() == "frr":
            return f"configure\nset system host-name {hostname}\nset interfaces ethernet eth0 address {ip_address}/24\ncommit\nsave\nexit"
        
        else:
            return f"# Generic Config\nhostname {hostname}\naddress {ip_address}"