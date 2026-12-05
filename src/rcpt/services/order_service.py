import re
import ipaddress
from rcpt.database.connection import SessionLocal
from rcpt.core.models.entities import ServiceOrder, Customer, Device


class OrderService:
    # Physical/logical interface names per supported vendor. Only letters + digits + "/" (and "-" inside the
    # vendor prefixes) are allowed, so nothing here can break out of a CLI template.
    INTERFACE_REGEX = re.compile(
        r"^(?:"
        # Cisco IOS / IOS-XE / IOS-XR and Arista EOS
        r"(?:GigabitEthernet|TenGigabitEthernet|TwentyFiveGigE|FortyGigabitEthernet|HundredGigE|TenGigE|FastEthernet"
        r"|Ethernet|Eth|Port-channel|Bundle-Ether|Loopback|Vlan|Tunnel)[0-9/]+"
        # Juniper Junos
        r"|(?:ge|xe|et|fe)-[0-9/]+|ae[0-9]+|lo0|irb"
        # MikroTik RouterOS
        r"|(?:ether|sfp-sfpplus|sfp28-|sfpplus|sfp|qsfpplus|combo|bridge|wlan|vlan)[0-9]+"
        # FRR / Linux
        r"|(?:eth|ens|eno)[0-9]+|enp[0-9]+s[0-9]+|lo"
        r")$",
        re.IGNORECASE,
    )

    DEFAULT_TICKETS = [
        {"title": "Provision 10G Core Trunk", "description": "Configure high-capacity 10G trunk interface", "interface_name": "TenGigE0/0/1", "target_ip": "172.16.50.1", "subnet_mask": "255.255.255.252", "vlan_id": 50, "vlan_name": "CORE_TRUNK"},
        {"title": "Setup Branch Voice VLAN", "description": "Provision VoIP subnet and interface", "interface_name": "ge-0/0/1", "target_ip": "192.168.20.1", "subnet_mask": "255.255.255.0", "vlan_id": 200, "vlan_name": "VOIP_NET"},
        {"title": "Deploy OSPF Backbone Area 0", "description": "Configure OSPF backbone adjacency", "interface_name": "GigabitEthernet0/2", "target_ip": "172.16.100.1", "subnet_mask": "255.255.255.0", "vlan_id": 101, "vlan_name": "OSPF_AREA0"},
        {"title": "Provision BGP External Transit", "description": "Configure upstream BGP peering link", "interface_name": "ge-0/0/2", "target_ip": "172.16.100.2", "subnet_mask": "255.255.255.0", "vlan_id": 102, "vlan_name": "BGP_TRANSIT"},
        {"title": "DMZ Segment Isolation", "description": "Configure isolated DMZ subnet and VLAN", "interface_name": "GigabitEthernet0/3", "target_ip": "172.16.100.3", "subnet_mask": "255.255.255.0", "vlan_id": 103, "vlan_name": "DMZ_SECURE"},
        {"title": "Corporate Wi-Fi Management", "description": "Provision wireless management VLAN", "interface_name": "ge-0/0/3", "target_ip": "172.16.100.4", "subnet_mask": "255.255.255.0", "vlan_id": 104, "vlan_name": "WIFI_MGMT"},
    ]

    @staticmethod
    def validate_provisioning_params(interface_name: str, target_ip: str, subnet_mask: str, vlan_id: int) -> tuple[bool, str]:
        if not (1 <= vlan_id <= 4094):
            return False, f"VLAN ID must be between 1 and 4094 (got {vlan_id})."

        if not OrderService.INTERFACE_REGEX.match(interface_name or ""):
            return False, (
                f"Invalid interface name '{interface_name}'. Examples: GigabitEthernet0/1, Ethernet1 (Arista), "
                f"ge-0/0/1 (Juniper), ether1 / sfp1 (MikroTik), eth0 (FRR)."
            )

        try:
            ipaddress.IPv4Interface(f"{target_ip}/{subnet_mask}")
        except Exception as e:
            return False, f"Invalid IP/Subnet pair ({target_ip} / {subnet_mask}): {e}"

        return True, ""

    @staticmethod
    def seed_demo_tickets():
        """Explicitly seeds sample tickets for lab/demo environments."""
        with SessionLocal() as db:
            existing_titles = {o.title for o in db.query(ServiceOrder).all()}
            new_orders = []

            for t in OrderService.DEFAULT_TICKETS:
                if t["title"] not in existing_titles:
                    new_orders.append(ServiceOrder(
                        title=t["title"],
                        description=t["description"],
                        interface_name=t["interface_name"],
                        target_ip=t["target_ip"],
                        subnet_mask=t["subnet_mask"],
                        vlan_id=t["vlan_id"],
                        vlan_name=t["vlan_name"],
                        status="Pending",
                    ))

            if new_orders:
                db.add_all(new_orders)
                db.commit()

    @staticmethod
    def create_order(
        title: str,
        description: str,
        customer_id: int = None,
        device_id: int = None,
        interface_name: str = "GigabitEthernet0/1",
        target_ip: str = "10.0.0.1",
        subnet_mask: str = "255.255.255.0",
        vlan_id: int = 100,
        vlan_name: str = "DATA_VLAN",
    ):
        is_valid, err_msg = OrderService.validate_provisioning_params(interface_name, target_ip, subnet_mask, vlan_id)
        if not is_valid:
            raise ValueError(err_msg)

        with SessionLocal() as db:
            if customer_id is not None and not db.query(Customer).filter(Customer.id == customer_id).first():
                raise ValueError(f"Customer ID {customer_id} does not exist.")
            if device_id is not None and not db.query(Device).filter(Device.id == device_id).first():
                raise ValueError(f"Device ID {device_id} does not exist.")

            order = ServiceOrder(
                title=title,
                description=description,
                customer_id=customer_id,
                device_id=device_id,
                interface_name=interface_name,
                target_ip=target_ip,
                subnet_mask=subnet_mask,
                vlan_id=vlan_id,
                vlan_name=vlan_name,
                status="Pending",
            )
            db.add(order)
            db.commit()
            db.refresh(order)
            return order

    @staticmethod
    def update_order(
        order_id: int,
        customer_id: int = None,
        title: str = None,
        description: str = None,
        status: str = None,
        device_id: int | None = ...,
    ):
        with SessionLocal() as db:
            order = db.query(ServiceOrder).filter(ServiceOrder.id == order_id).first()
            if not order:
                raise ValueError(f"Order ID {order_id} not found.")

            if customer_id is not None:
                if not db.query(Customer).filter(Customer.id == customer_id).first():
                    raise ValueError(f"Customer ID {customer_id} does not exist.")
                order.customer_id = customer_id

            if device_id is not ...:
                if device_id is not None and not db.query(Device).filter(Device.id == device_id).first():
                    raise ValueError(f"Device ID {device_id} does not exist.")
                order.device_id = device_id

            if title is not None:
                order.title = title
            if description is not None:
                order.description = description
            if status is not None:
                order.status = status

            db.commit()
            db.refresh(order)
            return order

    @staticmethod
    def delete_order(order_id: int) -> bool:
        with SessionLocal() as db:
            order = db.query(ServiceOrder).filter(ServiceOrder.id == order_id).first()
            if not order:
                raise ValueError(f"Order ID {order_id} not found.")
            db.delete(order)
            db.commit()
            return True

    @staticmethod
    def update_order_status(order_id: int, new_status: str):
        with SessionLocal() as db:
            order = db.query(ServiceOrder).filter(ServiceOrder.id == order_id).first()
            if order:
                order.status = new_status
                db.commit()

    @staticmethod
    def get_all_orders():
        with SessionLocal() as db:
            return db.query(ServiceOrder).all()

    @staticmethod
    def validate_and_bind_device(order_id: int, device_id: int) -> tuple[bool, str]:
        with SessionLocal() as db:
            order = db.query(ServiceOrder).filter(ServiceOrder.id == order_id).first()
            if not order:
                return False, f"Service Order #{order_id} was not found."
            device = db.query(Device).filter(Device.id == device_id).first()
            if not device:
                return False, f"Target Device #{device_id} was not found."

            if order.customer_id is not None and device.customer_id is not None and order.customer_id != device.customer_id:
                return False, (
                    f"Tenant mismatch: Ticket #{order.id} belongs to Customer #{order.customer_id}, "
                    f"but {device.hostname} belongs to Customer #{device.customer_id}."
                )

            if order.device_id is not None and order.device_id != device.id:
                bound_dev = db.query(Device).filter(Device.id == order.device_id).first()
                bound_name = bound_dev.hostname if bound_dev else f"Device #{order.device_id}"
                return False, (
                    f"Device binding conflict: Ticket #{order.id} is locked to {bound_name}. "
                    f"Select {bound_name} or update the ticket's target device first."
                )

            if order.device_id is None:
                order.device_id = device.id
                db.commit()

            return True, ""