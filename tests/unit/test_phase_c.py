import pytest
from rcpt.services.ipam_service import IPAMService
from rcpt.services.order_service import OrderService
from rcpt.services.device_service import DeviceService


def test_ipam_dynamic_allocation_and_subnet_exhaustion():
    # /30 subnet (10.253.0.0/30) has exactly 2 usable host IPs: .1 and .2
    dev = DeviceService.register_device("RTR-IPAM-01", "10.253.0.1", "cisco_ios")
    order = OrderService.create_order(
        title="IPAM Pool Test 1",
        description="Consumes second host in /30",
        device_id=dev.id,
        interface_name="GigabitEthernet0/1",
        target_ip="10.253.0.2",
        subnet_mask="255.255.255.252",
        vlan_id=310,
        vlan_name="IPAM_310",
    )
    try:
        # Both .1 (device) and .2 (order) are taken -> /30 must raise exhaustion error
        with pytest.raises(RuntimeError, match="exhausted"):
            IPAMService.allocate_next_subnet_and_vlan(pool_cidr="10.253.0.0/30", device_id=dev.id)

        # Excluding the active order frees .2 for reallocation
        free_ip, free_mask, free_vlan = IPAMService.allocate_next_subnet_and_vlan(
            pool_cidr="10.253.0.0/30",
            device_id=dev.id,
            exclude_order_id=order.id,
        )
        assert free_ip == "10.253.0.2"
        assert free_mask == "255.255.255.252"
        assert free_vlan >= 100
    finally:
        OrderService.delete_order(order.id)
        DeviceService.delete_device(dev.id)


def test_ipam_conflict_blocking_ip_vlan_interface_and_live_config():
    dev = DeviceService.register_device("RTR-CONFLICT-01", "10.254.0.1", "cisco_ios")
    existing_order = OrderService.create_order(
        title="Existing Production Circuit",
        description="Occupies 10.254.10.1, VLAN 320, Gi0/1",
        device_id=dev.id,
        interface_name="GigabitEthernet0/1",
        target_ip="10.254.10.1",
        subnet_mask="255.255.255.0",
        vlan_id=320,
        vlan_name="PROD_320",
    )
    try:
        # 1. Duplicate IP across tickets must be blocked
        ok_ip, msg_ip = IPAMService.validate_deployment_conflicts(
            target_ip="10.254.10.1",
            subnet_mask="255.255.255.0",
            vlan_id=321,
            interface_name="GigabitEthernet0/2",
            device_id=dev.id,
        )
        assert ok_ip is False
        assert "IP conflict" in msg_ip

        # 2. Duplicate VLAN on same device must be blocked
        ok_vlan, msg_vlan = IPAMService.validate_deployment_conflicts(
            target_ip="10.254.11.1",
            subnet_mask="255.255.255.0",
            vlan_id=320,
            interface_name="GigabitEthernet0/2",
            device_id=dev.id,
        )
        assert ok_vlan is False
        assert "VLAN conflict" in msg_vlan

        # 3. Duplicate interface on same device must be blocked
        ok_if, msg_if = IPAMService.validate_deployment_conflicts(
            target_ip="10.254.12.1",
            subnet_mask="255.255.255.0",
            vlan_id=322,
            interface_name="GigabitEthernet0/1",
            device_id=dev.id,
        )
        assert ok_if is False
        assert "Interface conflict" in msg_if

        # 4. IP already present in live running config must be blocked
        ok_live, msg_live = IPAMService.validate_deployment_conflicts(
            target_ip="10.254.99.1",
            subnet_mask="255.255.255.0",
            vlan_id=325,
            interface_name="GigabitEthernet0/3",
            device_id=dev.id,
            running_config="interface Loopback0\n ip address 10.254.99.1 255.255.255.255\n",
        )
        assert ok_live is False
        assert "Live router conflict" in msg_live

        # 5. Clean non-overlapping parameters pass validation
        ok_clean, err_clean = IPAMService.validate_deployment_conflicts(
            target_ip="10.254.50.1",
            subnet_mask="255.255.255.0",
            vlan_id=350,
            interface_name="GigabitEthernet0/4",
            device_id=dev.id,
            running_config="hostname RTR-CONFLICT-01\n",
        )
        assert ok_clean is True
        assert err_clean == ""
    finally:
        OrderService.delete_order(existing_order.id)
        DeviceService.delete_device(dev.id)