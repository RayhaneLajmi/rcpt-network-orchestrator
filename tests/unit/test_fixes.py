"""Regression tests for the bugs fixed in the November 2026 review."""
import os
from pathlib import Path

import pytest

from rcpt.adapters.base import RouterAdapter
from rcpt.services.config_service import DEFAULT_CONFIG, ConfigService
from rcpt.services.order_service import OrderService
from rcpt.web.schemas import safe_text

from tests.unit.test_web_api import H, PW, admin, app_client  # noqa: F401  (fixtures)


@pytest.mark.parametrize("name", [
    "GigabitEthernet0/1", "TenGigE0/0/1", "Ethernet1", "Ethernet1/1", "Port-channel10", "Vlan100",
    "ge-0/0/1", "xe-1/0/0", "ae0", "ether1", "sfp1", "sfp-sfpplus1", "bridge1", "eth0", "ens3", "enp0s3", "lo",
])
def test_standard_interface_names_for_every_vendor_are_accepted(name):
    ok, err = OrderService.validate_provisioning_params(name, "10.1.2.1", "255.255.255.0", 100)
    assert ok, err


@pytest.mark.parametrize("name", ["", "Gi0/1; reload", "ether1\nreboot", "eth0 && ls", "foo", "ether"])
def test_bad_interface_names_are_rejected(name):
    ok, _ = OrderService.validate_provisioning_params(name, "10.1.2.1", "255.255.255.0", 100)
    assert not ok


def test_safe_text_reports_length_not_bad_characters():
    with pytest.raises(ValueError, match="too long"):
        safe_text("a" * 121)
    assert safe_text("a" * 200, max_len=240) == "a" * 200
    with pytest.raises(ValueError, match="unsupported characters"):
        safe_text("drop; table")


def test_ticket_description_up_to_240_chars(admin):
    body = {"title": "T", "description": "d" * 240, "interface_name": "ether1", "target_ip": "10.9.9.1",
            "subnet_mask": "255.255.255.0", "vlan_id": 42, "vlan_name": "V42"}
    r = admin.post("/api/orders", json=body, headers=H)
    assert r.status_code == 201, r.text
    r = admin.post("/api/orders", json={**body, "description": "d" * 241}, headers=H)
    assert r.status_code == 422 and "too long" in r.text


def test_default_subnet_scan_respects_size_limit(admin, monkeypatch):
    monkeypatch.setattr(ConfigService, "load_config", staticmethod(lambda: {**DEFAULT_CONFIG, "default_subnet": "10.0.0.0/8"}))
    r = admin.post("/api/discovery/scan", json={}, headers=H)
    assert r.status_code == 422 and "too large" in r.text


def test_settings_reject_huge_default_subnet(admin):
    body = {"ssh_username": "admin", "ssh_port": 22, "default_subnet": "10.0.0.0/8", "timeout_seconds": 10}
    assert admin.put("/api/settings", json=body, headers=H).status_code == 422


def test_load_config_returns_a_copy(tmp_path, monkeypatch):
    import rcpt.services.config_service as cs
    monkeypatch.setattr(cs, "CONFIG_PATH", str(tmp_path / "missing" / "config.json"))  # unwritable -> defaults
    cfg = ConfigService.load_config()
    cfg["ssh_username"] = "mutated"
    assert DEFAULT_CONFIG["ssh_username"] == "admin"


def test_vault_key_lives_in_rcpt_home(tmp_path, monkeypatch):
    from rcpt.security.vault import CredentialVault
    monkeypatch.delenv("RCPT_VAULT_KEY", raising=False)
    monkeypatch.setenv("RCPT_HOME", str(tmp_path))
    v = CredentialVault()
    assert v.key_path == tmp_path / "vault.key" and v.key_path.exists()
    assert v.decrypt(v.encrypt("s3cret")) == "s3cret"


def test_connection_errors_are_explained():
    import paramiko
    from rcpt.security.ssh_keys import HostKeyVerificationError
    msg = "Unknown SSH host key for 10.0.0.1 (ssh-ed25519). Turn on Trust new routers automatically in Settings."
    assert RouterAdapter.describe_error(HostKeyVerificationError(msg)) == msg
    assert "username and password" in RouterAdapter.describe_error(paramiko.AuthenticationException("bad"))
    assert "timed out" in RouterAdapter.describe_error(TimeoutError())


def test_ticket_not_left_in_progress_when_deploy_crashes(admin, monkeypatch):
    from rcpt.services.ssh_service import SSHService
    cust = admin.post("/api/customers", json={"name": "C"}, headers=H).json()
    dev = admin.post("/api/devices", json={"hostname": "r1", "ip_address": "10.0.0.1", "vendor": "cisco_ios",
                                           "customer_id": cust["id"]}, headers=H).json()
    order = admin.post("/api/orders", json={"title": "T", "interface_name": "GigabitEthernet0/1", "target_ip": "10.50.0.1",
                                            "subnet_mask": "255.255.255.0", "vlan_id": 77, "vlan_name": "V77"}, headers=H).json()
    monkeypatch.setattr(SSHService, "fetch_running_config", classmethod(lambda cls, *a, **k: (False, "offline")))

    def boom(*a, **k):
        raise RuntimeError("adapter exploded")
    monkeypatch.setattr(SSHService, "execute_with_rollback", classmethod(lambda cls, *a, **k: boom()))

    from fastapi.testclient import TestClient
    c = TestClient(admin.app, raise_server_exceptions=False)
    c.cookies = admin.cookies
    r = c.post("/api/deploy", json={"device_id": dev["id"], "order_id": order["id"]}, headers=H)
    assert r.status_code == 500
    status = next(o["status"] for o in admin.get("/api/orders").json() if o["id"] == order["id"])
    assert status == "Failed"


def test_trust_first_use_setting(tmp_path, monkeypatch, admin):
    import paramiko
    from rcpt.security.ssh_keys import HostKeyVerificationError, KnownHostsPolicy
    monkeypatch.delenv("RCPT_TRUST_FIRST_SSH", raising=False)
    kh = tmp_path / "known_hosts"; kh.touch()
    key, other = paramiko.RSAKey.generate(1024), paramiko.RSAKey.generate(1024)

    def client():
        c = paramiko.SSHClient(); c.load_host_keys(str(kh)); return c

    cfg = {**DEFAULT_CONFIG}
    monkeypatch.setattr(ConfigService, "load_config", staticmethod(lambda: dict(cfg)))
    with pytest.raises(HostKeyVerificationError, match="Settings"):       # off: unknown key refused
        KnownHostsPolicy(kh).missing_host_key(client(), "10.0.0.9", key)

    cfg["ssh_trust_first_use"] = True                                     # on: first key is saved
    KnownHostsPolicy(kh).missing_host_key(client(), "10.0.0.9", key)
    assert "10.0.0.9" in kh.read_text()
    c = client(); assert c.get_host_keys().lookup("10.0.0.9")

    h = paramiko.HostKeys(); h.load(str(kh))                              # still on: a CHANGED key is refused
    c = paramiko.SSHClient(); c._host_keys = h
    with pytest.raises(HostKeyVerificationError, match="CHANGED"):
        KnownHostsPolicy(kh).missing_host_key(c, "10.0.0.9", other)


def test_settings_toggle_is_saved_and_audited(admin, tmp_path, monkeypatch):
    import rcpt.services.config_service as cs
    monkeypatch.setattr(cs, "CONFIG_PATH", str(tmp_path / "config.json"))
    body = {"ssh_username": "admin", "ssh_port": 22, "default_subnet": "192.168.1.0/24", "timeout_seconds": 10,
            "ssh_trust_first_use": True}
    assert admin.put("/api/settings", json=body, headers=H).status_code == 200
    assert admin.get("/api/settings").json()["ssh_trust_first_use"] is True
    events = [e["event"] for e in admin.get("/api/security-events").json()]
    assert "ssh_trust_first_use_enabled" in events


# --------------------------------------------------------------------------- IPAM hands out genuinely free values
def test_ipam_vlan_unique_across_devices_and_failed_tickets_stay_reserved():
    from rcpt.services.device_service import DeviceService
    from rcpt.services.ipam_service import IPAMService
    from rcpt.services.order_service import OrderService

    pool = "10.252.7.0/29"
    d1 = DeviceService.register_device("RTR-IPAM-A", "10.252.9.1", "cisco_ios")
    d2 = DeviceService.register_device("RTR-IPAM-B", "10.252.9.2", "cisco_ios")
    ip1, mask, vlan1 = IPAMService.allocate_next_subnet_and_vlan(pool_cidr=pool, device_id=d1.id)
    o1 = OrderService.create_order(title="A", description="", device_id=d1.id, interface_name="ether2", target_ip=ip1,
                                   subnet_mask=mask, vlan_id=vlan1, vlan_name="A")
    OrderService.update_order_status(o1.id, "Failed")
    try:
        # Another router must not get the same VLAN, and a failed ticket still holds its IP.
        ip2, _, vlan2 = IPAMService.allocate_next_subnet_and_vlan(pool_cidr=pool, device_id=d2.id)
        assert ip2 != ip1 and vlan2 != vlan1
        ok, msg = IPAMService.validate_deployment_conflicts(ip2, mask, vlan1, "eth1", device_id=d2.id)
        assert not ok and "VLAN conflict" in msg
        # Cancelling releases both.
        OrderService.update_order_status(o1.id, "Cancelled")
        ip3, _, vlan3 = IPAMService.allocate_next_subnet_and_vlan(pool_cidr=pool, device_id=d2.id)
        assert ip3 == ip1 and vlan3 == vlan1
    finally:
        OrderService.delete_order(o1.id)
        DeviceService.delete_device(d1.id)
        DeviceService.delete_device(d2.id)


def test_create_ticket_with_reserved_ip_is_refused():
    from fastapi import HTTPException
    from rcpt.services.ipam_service import IPAMService
    from rcpt.services.order_service import OrderService
    from rcpt.web.resources import create_order
    from rcpt.web.schemas import OrderIn

    o = OrderService.create_order(title="Holder", description="", interface_name="eth1", target_ip="10.252.8.5",
                                  subnet_mask="255.255.255.0", vlan_id=3901, vlan_name="H")
    try:
        body = OrderIn(title="Dup", interface_name="eth2", target_ip="10.252.8.5", subnet_mask="255.255.255.0",
                       vlan_id=3902, vlan_name="D")
        with pytest.raises(HTTPException) as exc:
            create_order(body, None)
        assert exc.value.status_code == 409 and "IP conflict" in exc.value.detail
    finally:
        OrderService.delete_order(o.id)


# --------------------------------------------------------------------------- discovery vendor guess
@pytest.mark.parametrize("banner,ports,expected", [
    ("SSH-2.0-OpenSSH_9.0", [22], "frr"),                         # FRR on Linux: plain OpenSSH
    ("SSH-2.0-ROSSSH", [22, 23, 8291, 8728], "mikrotik_ros"),
    ("", [22, 8291], "mikrotik_ros"),                             # Winbox port even without a banner
    ("SSH-2.0-Cisco-1.25", [22, 23], "cisco_ios"),
    ("SSH-2.0-OpenSSH_7.5", [22, 830], "juniper_junos"),          # Junos: OpenSSH + NETCONF
    ("SSH-2.0-OpenSSH_8.9", [22, 2605], "frr"),
    ("", [23], "cisco_ios"),
    ("", [22], None),
])
def test_discovery_vendor_from_banner_and_ports(banner, ports, expected):
    from rcpt.services.discovery_service import DiscoveryService
    assert DiscoveryService.infer_vendor(banner, ports)[0] == expected


# --------------------------------------------------------------------------- IPAM skips values found on the network
def test_parse_running_config_finds_ips_and_vlans_for_each_vendor():
    from rcpt.services.ipam_service import IPAMService
    cfg = "\n".join([
        "vlan 150-152,160",                                   # Cisco/Arista
        "interface Vlan170",
        "interface GigabitEthernet0/1.180",
        " encapsulation dot1Q 180",
        " switchport trunk allowed vlan 190,191",
        "/interface vlan add interface=ether2 name=v200 vlan-id=200",   # MikroTik
        "interface eth1.210",                                # FRR/Linux
        " ip address 172.16.100.3/24",
        "/ip address add address=172.16.100.4/24 interface=v200",
    ])
    ips, vlans = IPAMService.parse_running_config(cfg)
    assert {"172.16.100.3", "172.16.100.4"} <= ips
    assert {150, 151, 152, 160, 170, 180, 190, 191, 200, 210} <= vlans


def test_allocate_skips_router_and_live_values():
    from rcpt.services.ipam_service import IPAMService
    pool = "10.251.4.0/29"   # hosts .1-.6, nothing in the test DB uses it
    r = IPAMService.allocate(
        pool_cidr=pool, extra_used_ips={"10.251.4.1"}, extra_used_vlans={3990},
        is_ip_live=lambda ip: ip == "10.251.4.2",
    )
    assert r["target_ip"] == "10.251.4.3"
    assert any("10.251.4.1" in x and "router" in x for x in r["skipped"])
    assert any("10.251.4.2" in x and "network" in x for x in r["skipped"])
