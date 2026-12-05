import pytest
from fastapi.testclient import TestClient

from rcpt.database.connection import Base, SessionLocal, engine, init_db
from rcpt.web.app import create_app

H = {"X-RCPT-CSRF": "1"}
PW = "Str0ng-passw0rd!"


@pytest.fixture()
def app_client():
    Base.metadata.drop_all(bind=engine)
    init_db()
    with TestClient(create_app()) as c:
        yield c


def login(client, user, pw=PW):
    return client.post("/api/auth/login", json={"username": user, "password": pw}, headers=H)


def make_user(client, name, role):
    r = client.post("/api/users", json={"username": name, "password": PW, "role": role}, headers=H)
    assert r.status_code == 201, r.text
    # new users must change their temporary password before doing anything else
    other = TestClient(client.app)
    assert login(other, name).status_code == 200
    r = other.post("/api/auth/change-password", json={"current_password": PW, "new_password": PW + "x"}, headers=H)
    assert r.status_code == 200, r.text
    return other


@pytest.fixture()
def admin(app_client):
    r = app_client.post("/api/auth/setup", json={"username": "boss", "password": PW}, headers=H)
    assert r.status_code == 200, r.text
    return app_client


# ------------------------------------------------------------------ setup & login
def test_first_run_setup_only_once(app_client):
    assert app_client.get("/api/auth/status").json()["setup_required"] is True
    assert app_client.post("/api/auth/setup", json={"username": "boss", "password": PW}, headers=H).status_code == 200
    assert app_client.get("/api/auth/status").json()["setup_required"] is False
    assert app_client.post("/api/auth/setup", json={"username": "evil", "password": PW}, headers=H).status_code == 409


def test_weak_password_rejected(app_client):
    r = app_client.post("/api/auth/setup", json={"username": "boss", "password": "short"}, headers=H)
    assert r.status_code == 422


def test_api_requires_auth(app_client):
    assert app_client.get("/api/devices").status_code == 401


def test_csrf_header_required(admin):
    assert admin.post("/api/customers", json={"name": "A"}).status_code == 403


def test_login_failure_is_generic_and_locks(admin):
    c = TestClient(admin.app)
    bad = c.post("/api/auth/login", json={"username": "nobody", "password": "x"}, headers=H)
    assert bad.status_code == 401 and bad.json()["detail"] == "Invalid username or password."
    for _ in range(5):
        assert login(c, "boss", "wrong-password").status_code == 401
    assert login(c, "boss", PW).status_code == 429  # locked even with the right password


def test_session_cookie_is_httponly_samesite(app_client):
    r = app_client.post("/api/auth/setup", json={"username": "boss", "password": PW}, headers=H)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_logout_clears_access(admin):
    admin.post("/api/auth/logout", headers=H)
    assert admin.get("/api/auth/me").status_code == 401


# ------------------------------------------------------------------ roles
def test_role_matrix(admin):
    viewer = make_user(admin, "vee", "viewer")
    operator = make_user(admin, "opie", "operator")

    assert viewer.get("/api/customers").status_code == 200
    assert viewer.post("/api/customers", json={"name": "X"}, headers=H).status_code == 403
    assert viewer.get("/api/users").status_code == 403
    assert viewer.get("/api/snapshots").status_code == 403  # configs may hold secrets

    r = operator.post("/api/customers", json={"name": "Acme", "email": "a@acme.io"}, headers=H)
    assert r.status_code == 201
    cid = r.json()["id"]
    assert operator.delete(f"/api/customers/{cid}", headers=H).status_code == 403
    assert admin.delete(f"/api/customers/{cid}", headers=H).status_code == 200


def test_new_user_must_change_password_first(admin):
    admin.post("/api/users", json={"username": "newbie", "password": PW, "role": "operator"}, headers=H)
    c = TestClient(admin.app)
    assert login(c, "newbie").json()["must_change_password"] is True
    assert c.get("/api/customers").status_code == 403


def test_cannot_remove_last_admin(admin):
    me = admin.get("/api/auth/me").json()
    assert admin.patch(f"/api/users/{me['id']}", json={"role": "viewer"}, headers=H).status_code == 409
    assert admin.delete(f"/api/users/{me['id']}", headers=H).status_code == 409


def test_disabled_user_session_is_revoked(admin):
    op = make_user(admin, "opie", "operator")
    uid = op.get("/api/auth/me").json()["id"]
    admin.patch(f"/api/users/{uid}", json={"is_active": False}, headers=H)
    assert op.get("/api/customers").status_code == 401


def test_password_change_revokes_other_sessions(admin):
    second = TestClient(admin.app)
    login(second, "boss")
    r = admin.post("/api/auth/change-password", json={"current_password": PW, "new_password": PW + "2"}, headers=H)
    assert r.status_code == 200
    assert second.get("/api/auth/me").status_code == 401
    assert admin.get("/api/auth/me").status_code == 200  # the changing session is re-issued


# ------------------------------------------------------------------ data & validation
def test_device_credentials_never_returned_and_stored_encrypted(admin):
    r = admin.post("/api/devices", json={
        "hostname": "edge-1", "ip_address": "10.0.0.5", "vendor": "cisco",
        "ssh_username": "netops", "ssh_password": "hunter2-secret",
    }, headers=H)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["has_credentials"] is True and "ssh_password" not in body and "ssh_password_enc" not in body
    assert "hunter2" not in admin.get("/api/devices").text
    from rcpt.core.models.entities import Device
    with SessionLocal() as db:
        raw = db.get(Device, body["id"]).ssh_password_enc
    assert raw.startswith("enc::") and "hunter2" not in raw


def test_device_validation(admin):
    base = {"hostname": "edge-1", "ip_address": "10.0.0.5", "vendor": "cisco"}
    assert admin.post("/api/devices", json={**base, "vendor": "nokia"}, headers=H).status_code == 422
    assert admin.post("/api/devices", json={**base, "ip_address": "999.1.1.1"}, headers=H).status_code == 422
    assert admin.post("/api/devices", json={**base, "hostname": "bad host!"}, headers=H).status_code == 422
    assert admin.post("/api/devices", json={**base, "ip_address": "COM3"}, headers=H).status_code == 201


def test_cli_injection_blocked_in_tickets(admin):
    r = admin.post("/api/orders", json={"title": "t", "vlan_name": "A\nreload"}, headers=H)
    assert r.status_code == 422
    r = admin.post("/api/orders", json={"title": "t", "description": "x\r\nno shutdown"}, headers=H)
    assert r.status_code == 422


def test_duplicate_returns_409(admin):
    body = {"name": "A", "email": "dup@x.io"}
    assert admin.post("/api/customers", json=body, headers=H).status_code == 201
    assert admin.post("/api/customers", json=body, headers=H).status_code == 409


# ------------------------------------------------------------------ deploy
@pytest.fixture()
def target(admin, monkeypatch):
    dev = admin.post("/api/devices", json={"hostname": "r1", "ip_address": "10.9.9.9", "vendor": "cisco"}, headers=H).json()
    order = admin.post("/api/orders", json={"title": "T1", "device_id": dev["id"], "interface_name": "GigabitEthernet0/1",
                                            "target_ip": "172.16.100.7", "vlan_id": 120, "vlan_name": "CLIENT"}, headers=H).json()
    from rcpt.web import operations
    calls = {}
    monkeypatch.setattr(operations.SSHService, "fetch_running_config", staticmethod(lambda *a, **k: (True, "hostname r1\n")))

    def fake_exec(**kw):
        calls.update(kw)
        return True, "[VERIFY OK]", False, type("E", (), {"id": 1})()

    monkeypatch.setattr(operations.SSHService, "execute_with_rollback", staticmethod(fake_exec))
    return dev, order, calls


def test_preview_and_deploy_flow(admin, target):
    dev, order, calls = target
    r = admin.post("/api/deploy/preview", json={"device_id": dev["id"], "order_id": order["id"]}, headers=H)
    assert r.status_code == 200 and "172.16.100.7" in r.json()["candidate"]
    assert any(l["op"] == "add" for l in r.json()["diff"])

    r = admin.post("/api/deploy", json={"device_id": dev["id"], "order_id": order["id"]}, headers=H)
    assert r.status_code == 200 and r.json()["success"] is True
    assert calls["performed_by"] == "boss"
    orders = {o["id"]: o for o in admin.get("/api/orders").json()}
    assert orders[order["id"]]["status"] == "Deployed"
    assert admin.get("/api/snapshots").json()[0]["target_hostname"] == "r1"


def test_viewer_cannot_deploy_and_operator_cannot_send_raw_cli(admin, target):
    dev, order, _ = target
    viewer = make_user(admin, "vee", "viewer")
    operator = make_user(admin, "opie", "operator")
    payload = {"device_id": dev["id"], "order_id": order["id"]}
    assert viewer.post("/api/deploy", json=payload, headers=H).status_code == 403
    raw = {"device_id": dev["id"], "template_type": "custom", "custom_cli": "show version"}
    assert operator.post("/api/deploy", json=raw, headers=H).status_code == 403
    assert admin.post("/api/deploy", json=raw, headers=H).status_code == 200


def test_audit_csv_neutralises_formulas(admin):
    from rcpt.services.audit_service import AuditService
    AuditService.log_deployment("=HYPERLINK(1)", "cisco", "x", "SUCCESS", performed_by="boss")
    text = admin.get("/api/audit/deployments.csv").text
    assert "'=HYPERLINK" in text


# ------------------------------------------------------------------ direct provisioning, OSPF/BGP, backups
DIRECT = {"interface_name": "GigabitEthernet0/2", "target_ip": "172.16.100.50", "subnet_mask": "255.255.255.0", "vlan_id": 150}


def test_direct_provisioning_without_ticket(admin, target):
    dev, _, calls = target
    r = admin.post("/api/deploy/preview", json={"device_id": dev["id"], **DIRECT}, headers=H)
    assert r.status_code == 200 and "172.16.100.50" in r.json()["candidate"] and "VLAN_150" in r.json()["candidate"]
    r = admin.post("/api/deploy", json={"device_id": dev["id"], **DIRECT}, headers=H)
    assert r.status_code == 200 and r.json()["success"] is True
    assert calls["service_order_id"] is None and calls["performed_by"] == "boss"


def test_direct_provisioning_validation(admin, target):
    dev, _, _ = target
    assert admin.post("/api/deploy", json={"device_id": dev["id"]}, headers=H).status_code == 422  # nothing supplied
    bad_ip = {**DIRECT, "target_ip": "300.1.1.1"}
    assert admin.post("/api/deploy", json={"device_id": dev["id"], **bad_ip}, headers=H).status_code == 422
    injected = {**DIRECT, "vlan_name": "A\nreload"}
    assert admin.post("/api/deploy", json={"device_id": dev["id"], **injected}, headers=H).status_code == 422


def test_direct_provisioning_blocks_ip_conflict(admin, target):
    dev, order, _ = target  # the ticket already claims 172.16.100.7
    clash = {**DIRECT, "target_ip": order["target_ip"]}
    r = admin.post("/api/deploy", json={"device_id": dev["id"], **clash}, headers=H)
    assert r.status_code == 409 and "conflict" in r.json()["detail"].lower()


def test_ospf_and_bgp_templates(admin, target):
    dev, order, _ = target
    base = {"device_id": dev["id"], "order_id": order["id"]}
    r = admin.post("/api/deploy/preview", json={**base, "template_type": "ospf", "ospf_area": 5}, headers=H)
    assert r.status_code == 200 and "router ospf" in r.json()["candidate"] and "area 5" in r.json()["candidate"]

    r = admin.post("/api/deploy/preview", json={**base, "template_type": "bgp"}, headers=H)
    assert r.status_code == 422  # ASNs and neighbor are required

    bgp = {**base, "template_type": "bgp", "local_asn": 65001, "remote_asn": 65002, "neighbor_ip": "172.16.100.2"}
    r = admin.post("/api/deploy/preview", json=bgp, headers=H)
    assert r.status_code == 200
    cfg = r.json()["candidate"]
    assert "router bgp 65001" in cfg and "neighbor 172.16.100.2 remote-as 65002" in cfg


def test_snapshot_detail_and_dashboard_counts(admin, target):
    dev, order, _ = target
    admin.post("/api/deploy", json={"device_id": dev["id"], "order_id": order["id"]}, headers=H)
    snaps = admin.get(f"/api/snapshots?device_id={dev['id']}").json()
    assert len(snaps) == 1
    detail = admin.get(f"/api/snapshots/{snaps[0]['id']}").json()
    assert "hostname r1" in detail["config_text"]
    admin.post("/api/inventory", json={"serial_number": "SN1", "model_name": "ISR", "vendor": "Cisco"}, headers=H)
    d = admin.get("/api/dashboard").json()
    assert d["inventory_total"] == 1 and d["snapshots_total"] == 1
