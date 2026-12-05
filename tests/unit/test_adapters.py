import pytest
from rcpt.services.template_engine import TemplateEngine
from rcpt.adapters.virtual.frr_adapter import FRRVirtualAdapter


def test_template_engine_cisco():
    config = TemplateEngine.render_config(hostname="RTR-TEST-01", ip_address="192.168.10.1", vendor="Cisco")
    assert "hostname RTR-TEST-01" in config
    assert "192.168.10.1" in config


def test_template_engine_mikrotik():
    config = TemplateEngine.render_config(hostname="MT-TEST-01", ip_address="192.168.10.2", vendor="MikroTik")
    assert "identity set name=\"MT-TEST-01\"" in config
    assert "192.168.10.2/24" in config


def test_frr_adapter_rejects_unreachable_host_by_default():
    adapter = FRRVirtualAdapter()
    assert adapter.connect("127.0.0.1", "admin", "password", port=59999) is False
    assert adapter.connected is False


def test_frr_adapter_explicit_simulation_flow():
    adapter = FRRVirtualAdapter(simulate=True)
    assert adapter.connect("192.0.2.1", "admin", "password") is True
    res = adapter.deploy_configuration("hostname frr-test\ninterface eth0")
    assert res["success"] is True