import pytest
import paramiko
from pathlib import Path
from rcpt.adapters.factory import AdapterFactory
from rcpt.services.template_service import TemplateService
from rcpt.services.rollback_service import RollbackService
from rcpt.services.order_service import OrderService
from rcpt.security.vault import CredentialVault
from rcpt.security.ssh_keys import KnownHostsPolicy, HostKeyVerificationError


def test_adapter_factory_rejects_unknown_vendor():
    with pytest.raises(ValueError, match="Unsupported router vendor"):
        AdapterFactory.get_adapter("unknown_vendor_xyz")


def test_template_service_mikrotik_and_rejection():
    mikrotik_cfg = TemplateService.render_config(
        vendor="mikrotik_ros",
        context={
            "hostname": "MT-EDGE-01",
            "interface_name": "ether1",
            "description": "Uplink",
            "ip_address": "10.10.10.1",
            "netmask": "255.255.255.0",
            "vlan_id": 100,
            "vlan_name": "VLAN100",
        },
        template_type="interface",
    )
    assert '/system identity set name="MT-EDGE-01"' in mikrotik_cfg
    assert "10.10.10.1/24" in mikrotik_cfg

    with pytest.raises(ValueError, match="Unsupported vendor"):
        TemplateService.render_config(vendor="bogus_os", context={}, template_type="interface")


def test_rollback_service_juniper_and_cisco_negation():
    assert "rollback 1" in RollbackService.generate_rollback_commands("juniper_junos", "")
    cisco_rb = RollbackService.generate_rollback_commands(
        "cisco_ios",
        snapshot_config="hostname R1",
        failed_commands="interface GigabitEthernet0/1\n ip address 10.99.99.1 255.255.255.0\n vlan 99",
    )
    assert "no ip address 10.99.99.1 255.255.255.0" in cisco_rb
    assert "no vlan 99" in cisco_rb
    assert "hostname R1" in cisco_rb


def test_vault_roundtrip(tmp_path: Path):
    vault = CredentialVault(key_path=tmp_path / "vault.key")
    encrypted = vault.encrypt("S3cr3tRouterPass!")
    assert encrypted.startswith("enc::")
    assert vault.decrypt(encrypted) == "S3cr3tRouterPass!"


def test_ssh_host_key_verification_blocks_unknown_and_changed_keys(tmp_path: Path, monkeypatch):
    # Strict mode regardless of this machine's Settings toggle / environment.
    monkeypatch.setattr("rcpt.security.ssh_keys._trust_first_use_setting", lambda: False)
    monkeypatch.delenv("RCPT_TRUST_FIRST_SSH", raising=False)
    kh = tmp_path / "known_hosts"
    kh.touch()
    key1 = paramiko.RSAKey.generate(1024)
    key2 = paramiko.RSAKey.generate(1024)

    client = paramiko.SSHClient()
    policy = KnownHostsPolicy(known_hosts_path=kh, trust_on_first_use=False)
    with pytest.raises(HostKeyVerificationError, match="Unknown SSH host key"):
        policy.missing_host_key(client, "192.168.1.1", key1)

    # Register key1, then verify changed key2 raises security alert
    client.get_host_keys().add("192.168.1.1", key1.get_name(), key1)
    with pytest.raises(HostKeyVerificationError, match="CHANGED"):
        policy.missing_host_key(client, "192.168.1.1", key2)


def test_order_service_crud_lifecycle():
    created = OrderService.create_order(
        title="Test Phase A Circuit",
        description="Automated test ticket",
        interface_name="GigabitEthernet0/1",
        target_ip="10.250.1.1",
        subnet_mask="255.255.255.0",
        vlan_id=250,
        vlan_name="TEST_VLAN",
    )
    assert created.id is not None
    updated = OrderService.update_order(created.id, title="Updated Phase A Circuit", status="In Progress")
    assert updated.title == "Updated Phase A Circuit"
    assert updated.status == "In Progress"
    assert OrderService.delete_order(created.id) is True