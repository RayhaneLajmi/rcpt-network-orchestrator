import pytest
from rcpt.services.customer_service import CustomerService
from rcpt.services.device_service import DeviceService
from rcpt.services.order_service import OrderService
from rcpt.services.audit_service import AuditService
from rcpt.services.ssh_service import SSHService


def test_single_authoritative_audit_log_per_deployment():
    before_count = len(AuditService.get_all_logs())
    order = OrderService.create_order(
        title="Phase B Audit Test",
        description="Verify single log entry",
        interface_name="GigabitEthernet0/1",
        target_ip="10.251.1.1",
        subnet_mask="255.255.255.0",
        vlan_id=251,
        vlan_name="AUDIT_VLAN",
    )
    try:
        ok, log_text, rb, entry = SSHService.execute_with_rollback(
            host="127.0.0.1",
            port=59998,
            username="admin",
            password="secret",
            config_commands="hostname R-TEST",
            vendor="cisco_ios",
            hostname="R-TEST",
            service_order_id=order.id,
            device_id=None,
        )
        assert ok is False
        assert rb is False
        assert entry is not None
        assert entry.service_order_id == order.id
        assert entry.status == "FAILED"

        after_logs = AuditService.get_all_logs()
        assert len(after_logs) == before_count + 1
    finally:
        OrderService.delete_order(order.id)


def test_ticket_to_device_and_tenant_binding_enforcement():
    cust_a = CustomerService.create_customer("Tenant Alpha", "alpha_phaseb@example.com", "Alpha Corp")
    cust_b = CustomerService.create_customer("Tenant Beta", "beta_phaseb@example.com", "Beta Corp")
    dev_a1 = DeviceService.register_device("RTR-ALPHA-01", "10.252.1.1", "cisco_ios", customer_id=cust_a.id)
    dev_a2 = DeviceService.register_device("RTR-ALPHA-02", "10.252.1.2", "cisco_ios", customer_id=cust_a.id)
    dev_b1 = DeviceService.register_device("RTR-BETA-01", "10.252.2.1", "cisco_ios", customer_id=cust_b.id)

    order = OrderService.create_order(
        title="Alpha Dedicated Circuit",
        description="Tenant A circuit",
        customer_id=cust_a.id,
        interface_name="GigabitEthernet0/1",
        target_ip="10.252.10.1",
        subnet_mask="255.255.255.0",
        vlan_id=252,
        vlan_name="ALPHA_VLAN",
    )
    try:
        # Cross-tenant device must be rejected
        ok_cross, msg_cross = OrderService.validate_and_bind_device(order.id, dev_b1.id)
        assert ok_cross is False
        assert "Tenant mismatch" in msg_cross

        # Valid tenant device binds cleanly
        ok_bind, _ = OrderService.validate_and_bind_device(order.id, dev_a1.id)
        assert ok_bind is True

        # Subsequent attempt to deploy the same ticket to a different device must be blocked
        ok_conflict, msg_conflict = OrderService.validate_and_bind_device(order.id, dev_a2.id)
        assert ok_conflict is False
        assert "Device binding conflict" in msg_conflict
    finally:
        OrderService.delete_order(order.id)
        DeviceService.delete_device(dev_a1.id)
        DeviceService.delete_device(dev_a2.id)
        DeviceService.delete_device(dev_b1.id)
        CustomerService.delete_customer(cust_a.id)
        CustomerService.delete_customer(cust_b.id)