"""Operational endpoints: dashboard, health checks, discovery, IPAM, preview/deploy, audit, backups, settings."""
from __future__ import annotations

import csv
import difflib
import io
import ipaddress
import platform
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from rcpt.core.models.entities import ConfigSnapshot, Customer, Device, DeploymentLog, InventoryItem, ServiceOrder
from rcpt.core.validators.network_validator import NetworkValidator
from rcpt.database.connection import SessionLocal
from rcpt.services.audit_service import AuditService
from rcpt.services.backup_service import BackupService
from rcpt.services.config_service import ConfigService
from rcpt.services.device_service import DeviceService
from rcpt.services.discovery_service import DiscoveryService
from rcpt.services.ipam_service import IPAMService
from rcpt.services.order_service import OrderService
from rcpt.services.ping_service import PingService
from rcpt.services.ssh_service import SSHService
from rcpt.services.template_service import TemplateService
from rcpt.web import deps
from rcpt.web.schemas import DESCRIPTION_MAX, safe_text

router = APIRouter(prefix="/api", tags=["operations"], dependencies=[Depends(deps.csrf_guard)])

_device_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(device_id: int) -> threading.Lock:
    with _locks_guard:
        return _device_locks.setdefault(device_id, threading.Lock())


# --------------------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(_=Depends(deps.viewer)):
    with SessionLocal() as db:
        devices = db.query(Device).all()
        orders = db.query(ServiceOrder).all()
        logs = db.query(DeploymentLog).order_by(DeploymentLog.timestamp.desc()).limit(8).all()
        total_logs = db.query(DeploymentLog).count()
        failed_logs = db.query(DeploymentLog).filter(DeploymentLog.status != "SUCCESS").count()
        snapshots = db.query(ConfigSnapshot).count()
        customers = db.query(Customer).count()
        inventory = db.query(InventoryItem).count()

    by_status: dict[str, int] = {}
    for o in orders:
        by_status[o.status or "Unknown"] = by_status.get(o.status or "Unknown", 0) + 1
    return {
        "devices_total": len(devices),
        "devices_online": sum(1 for d in devices if d.is_online),
        "customers_total": customers,
        "inventory_total": inventory,
        "orders_by_status": by_status,
        "deployments_total": total_logs,
        "deployments_failed": failed_logs,
        "snapshots_total": snapshots,
        "recent_deployments": [_log_out(l) for l in logs],
    }


# --------------------------------------------------------------------------- health / discovery
@router.post("/devices/check-all")
def check_all(_=Depends(deps.operator)):
    devices = DeviceService.get_all_devices()

    def probe(d):
        return PingService.probe_device(d.id, d.ip_address, d.ssh_port or 22)

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(probe, devices))
    for r in results:
        DeviceService.update_online_status(r["device_id"], r["is_online"])
    return results


@router.post("/devices/{device_id}/check")
def check_one(device_id: int, _=Depends(deps.operator)):
    with SessionLocal() as db:
        dev = db.get(Device, device_id)
        if not dev:
            raise HTTPException(404, "Not found.")
        ip, port = dev.ip_address, dev.ssh_port or 22
    result = PingService.probe_device(device_id, ip, port)
    DeviceService.update_online_status(device_id, result["is_online"])
    return result


MIN_SCAN_PREFIX = 20  # a /20 is 4094 hosts; anything larger takes ages and looks like a port scan


def _scan_network(cidr: str) -> str:
    try:
        net = ipaddress.IPv4Network(cidr.strip(), strict=False)
    except ValueError:
        raise ValueError("Invalid CIDR.")
    if net.prefixlen < MIN_SCAN_PREFIX:
        raise ValueError(f"Scan range too large; use /{MIN_SCAN_PREFIX} or smaller.")
    return str(net)


class ScanBody(BaseModel):
    cidr: str | None = None

    @field_validator("cidr")
    @classmethod
    def _cidr(cls, v):
        return _scan_network(v) if v else None


@router.get("/discovery/subnets")
def local_subnets(_=Depends(deps.operator)):
    return {"subnets": DiscoveryService.get_local_subnets(), "serial_ports": DiscoveryService.scan_serial_ports()}


@router.post("/discovery/scan")
def scan(body: ScanBody, _=Depends(deps.operator)):
    cidr = body.cidr
    if not cidr:
        # The saved default subnet must obey the same size limit as a typed one.
        try:
            cidr = _scan_network(ConfigService.load_config().get("default_subnet") or "")
        except ValueError as exc:
            raise HTTPException(422, f"Default discovery subnet in Settings: {exc}")
    return DiscoveryService.scan_subnet(cidr)


def _ip_answers(ip: str) -> bool:
    """True if something on the network already uses this IP (an echo reply with a TTL; 'unreachable' doesn't count)."""
    is_win = platform.system().lower() == "windows"
    cmd = ["ping", "-n", "1", "-w", "400", ip] if is_win else ["ping", "-c", "1", "-W", "1", ip]
    kwargs = {"capture_output": True, "text": True, "timeout": 3}
    if is_win:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        out = subprocess.run(cmd, **kwargs).stdout or ""
    except Exception:
        return False
    return "ttl=" in out.lower()


@router.get("/ipam/next")
def ipam_next(device_id: int | None = None, live: bool = True, _=Depends(deps.operator)):
    """Next free IP/VLAN. With live=true it also skips values on the target router and IPs that answer a ping."""
    router_ips: set[str] = set()
    router_vlans: set[int] = set()
    router_checked, router_error = False, None
    if live and device_id is not None:
        with SessionLocal() as db:
            device = db.get(Device, device_id)
            if device:
                db.expunge(device)
        if not device:
            raise HTTPException(404, "Device not found.")
        host, port, username, password = _connection(device, DeployBody(device_id=device.id))
        ok, text = SSHService.fetch_running_config(host, port, username, password, device.vendor)
        if ok and not text.lstrip().startswith("!"):
            router_ips, router_vlans = IPAMService.parse_running_config(text)
            router_checked = True
        else:
            router_error = text
    try:
        r = IPAMService.allocate(
            device_id=device_id, extra_used_ips=router_ips, extra_used_vlans=router_vlans,
            is_ip_live=_ip_answers if live else None,
        )
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    r.update(router_checked=router_checked, router_error=router_error)
    return r


# --------------------------------------------------------------------------- preview / deploy
TEMPLATE_TYPES = ("interface", "ospf", "bgp")
MAX_CLI_LINES = 500
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class DeployBody(BaseModel):
    device_id: int
    order_id: int | None = None
    template_type: str = "interface"
    custom_cli: str | None = Field(default=None, max_length=50_000)
    # optional per-request overrides; never persisted
    username: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, max_length=256)
    # direct provisioning (no ticket): supply the parameters a ticket would otherwise carry
    interface_name: str | None = None
    target_ip: str | None = None
    subnet_mask: str | None = None
    vlan_id: int | None = Field(default=None, ge=1, le=4094)
    vlan_name: str | None = Field(default=None, max_length=40)
    description: str | None = None
    # template extras
    ospf_area: int | None = Field(default=None, ge=0, le=4294967295)
    ospf_process_id: int | None = Field(default=None, ge=1, le=65535)
    local_asn: int | None = Field(default=None, ge=1, le=4294967295)
    remote_asn: int | None = Field(default=None, ge=1, le=4294967295)
    neighbor_ip: str | None = None
    router_id: str | None = None

    @field_validator("neighbor_ip", "router_id")
    @classmethod
    def _ipv4(cls, v):
        if not v:
            return None
        try:
            return str(ipaddress.IPv4Address(v.strip()))
        except ValueError:
            raise ValueError("Must be an IPv4 address.")

    @field_validator("username")
    @classmethod
    def _user(cls, v):
        return safe_text(v, "Username")

    @field_validator("interface_name", "vlan_name")
    @classmethod
    def _txt(cls, v):
        return safe_text(v)

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return safe_text(v, "Description", DESCRIPTION_MAX)

    @field_validator("template_type")
    @classmethod
    def _tt(cls, v):
        if v not in TEMPLATE_TYPES + ("custom",):
            raise ValueError(f"Template type must be one of {', '.join(TEMPLATE_TYPES)}, custom.")
        return v


def _load_target(body: DeployBody):
    with SessionLocal() as db:
        device = db.get(Device, body.device_id)
        if not device:
            raise HTTPException(404, "Device not found.")
        order = db.get(ServiceOrder, body.order_id) if body.order_id else None
        if body.order_id and not order:
            raise HTTPException(404, "Ticket not found.")
        db.expunge_all()
    return device, order


def _connection(device: Device, body: DeployBody) -> tuple[str, int, str, str]:
    cfg = ConfigService.load_config()
    username = body.username or device.ssh_username or cfg.get("ssh_username", "admin")
    port = device.ssh_port or int(cfg.get("ssh_port", 22))
    password = body.password if body.password is not None else (device.ssh_password_enc or "")
    return device.ip_address, port, username, password


def _provisioning_params(order: ServiceOrder | None, body: DeployBody) -> dict:
    """Ticket values, or the direct-provisioning values from the request when no ticket is used."""
    if order:
        return {
            "interface_name": order.interface_name, "target_ip": order.target_ip, "subnet_mask": order.subnet_mask,
            "vlan_id": order.vlan_id, "vlan_name": order.vlan_name, "description": order.description or order.title or "",
        }
    missing = [k for k in ("interface_name", "target_ip", "subnet_mask", "vlan_id") if getattr(body, k) in (None, "")]
    if missing:
        raise HTTPException(422, "Select a ticket, or provide: " + ", ".join(missing) + ".")
    ok, err = OrderService.validate_provisioning_params(body.interface_name, body.target_ip, body.subnet_mask, body.vlan_id)
    if not ok:
        raise HTTPException(422, err)
    return {
        "interface_name": body.interface_name, "target_ip": body.target_ip, "subnet_mask": body.subnet_mask,
        "vlan_id": body.vlan_id, "vlan_name": body.vlan_name or f"VLAN_{body.vlan_id}",
        "description": body.description or "Direct Router Provisioning",
    }


def _render(device: Device, order: ServiceOrder | None, body: DeployBody, user) -> str:
    if body.template_type == "custom":
        if user.role != "admin":
            raise HTTPException(403, "Raw CLI deployment requires the admin role.")
        text = (body.custom_cli or "").replace("\r\n", "\n").strip()
        if not text:
            raise HTTPException(422, "Custom CLI is empty.")
        if CONTROL_RE.search(text) or len(text.splitlines()) > MAX_CLI_LINES:
            raise HTTPException(422, f"Custom CLI contains control characters or exceeds {MAX_CLI_LINES} lines.")
        return text

    params = _provisioning_params(order, body)
    context = {
        "hostname": device.hostname,
        "interface_name": params["interface_name"],
        "ip_address": params["target_ip"],
        "netmask": params["subnet_mask"],
        "vlan_id": params["vlan_id"],
        "vlan_name": params["vlan_name"],
        "description": params["description"],
    }
    for key in ("ospf_area", "ospf_process_id", "local_asn", "remote_asn", "neighbor_ip", "router_id"):
        val = getattr(body, key)
        if val is not None:
            context[key] = val
    valid, errors = NetworkValidator.validate_deployment_context(context)
    if not valid:
        raise HTTPException(422, "; ".join(errors))
    try:
        return TemplateService.render_config(device.vendor, context, body.template_type)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


def _structured_diff(running: str, candidate: str) -> list[dict]:
    a, b = running.splitlines(), candidate.splitlines()
    out: list[dict] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag == "equal":
            out += [{"op": "same", "text": t} for t in a[i1:i2]]
        else:
            out += [{"op": "del", "text": t} for t in a[i1:i2]]
            out += [{"op": "add", "text": t} for t in b[j1:j2]]
    return out


def _record_direct_deploy(device: Device, p: dict, entry) -> None:
    with SessionLocal() as db:
        order = ServiceOrder(
            title=f"Direct deploy: {p['interface_name']} on {device.hostname}"[:160],
            description=(p["description"] or "Direct Router Provisioning")[:DESCRIPTION_MAX],
            device_id=device.id, interface_name=p["interface_name"], target_ip=p["target_ip"],
            subnet_mask=p["subnet_mask"], vlan_id=int(p["vlan_id"]), vlan_name=p["vlan_name"], status="Deployed",
        )
        db.add(order)
        db.flush()
        if getattr(entry, "id", None):
            log = db.get(DeploymentLog, entry.id)
            if log and not log.service_order_id:
                log.service_order_id = order.id
        db.commit()


@router.post("/deploy/preview")
def preview(body: DeployBody, user=Depends(deps.operator)):
    device, order = _load_target(body)
    candidate = _render(device, order, body, user)
    host, port, username, password = _connection(device, body)

    running, running_error = "", None
    ok, text = SSHService.fetch_running_config(host, port, username, password, device.vendor)
    if ok:
        running = text
    else:
        running_error = text
    return {
        "candidate": candidate,
        "running_available": ok,
        "running_error": running_error,
        "diff": _structured_diff(running, candidate) if ok else [],
    }


@router.post("/deploy")
def deploy(body: DeployBody, user=Depends(deps.operator)):
    device, order = _load_target(body)
    candidate = _render(device, order, body, user)
    host, port, username, password = _connection(device, body)

    lock = _lock_for(device.id)
    if not lock.acquire(blocking=False):
        raise HTTPException(409, f"A deployment to {device.hostname} is already in progress.")
    try:
        if order:
            ok, err = OrderService.validate_and_bind_device(order.id, device.id)
            if not ok:
                raise HTTPException(409, err)

        # Pre-flight: take a backup and check the candidate against the live config and active tickets.
        pre_log = ""
        fetched, running = SSHService.fetch_running_config(host, port, username, password, device.vendor)
        if fetched:
            try:
                BackupService.save_snapshot(device.hostname, device.vendor, running, device.id, order.id if order else None)
            except Exception as exc:  # backup failure must not be silent, but should not hide the real error either
                pre_log += f"[BACKUP WARNING] {exc}\n"
        else:
            running = ""
            pre_log += "[PRE-FLIGHT] Could not read running config; skipping live-conflict check.\n"

        if body.template_type != "custom":
            p = _provisioning_params(order, body)
            valid, msg = IPAMService.validate_deployment_conflicts(
                p["target_ip"], p["subnet_mask"], p["vlan_id"], p["interface_name"],
                device_id=device.id, order_id=order.id if order else None, running_config=running,
            )
            if not valid:
                raise HTTPException(409, msg)

        if order:
            OrderService.update_order_status(order.id, "In Progress")

        try:
            success, log, rolled_back, entry = SSHService.execute_with_rollback(
                host=host,
                port=port,
                username=username,
                password=password,
                config_commands=candidate,
                vendor=device.vendor,
                hostname=device.hostname,
                service_order_id=order.id if order else None,
                device_id=device.id,
                performed_by=user.username,
            )
        except Exception:
            # Never leave the ticket stuck "In Progress" (that also hides it from the Deploy page's ticket list).
            if order:
                OrderService.update_order_status(order.id, "Failed")
            raise
        if order:
            OrderService.update_order_status(order.id, "Deployed" if success else ("Rolled Back" if rolled_back else "Failed"))
        elif success and body.template_type != "custom":
            # A direct (ticket-less) deployment still consumes an IP and VLAN: record it as a ticket so IPAM
            # never hands them out again.
            _record_direct_deploy(device, _provisioning_params(None, body), entry)
        return {
            "success": success,
            "rollback_triggered": rolled_back,
            "log": pre_log + log,
            "audit_id": getattr(entry, "id", None),
        }
    finally:
        lock.release()


# --------------------------------------------------------------------------- audit & backups
def _log_out(l: DeploymentLog) -> dict:
    return {
        "id": l.id,
        "timestamp": l.timestamp.isoformat() if l.timestamp else None,
        "service_order_id": l.service_order_id,
        "device_id": l.device_id,
        "target_hostname": l.target_hostname,
        "vendor": l.vendor,
        "sha256_hash": l.sha256_hash,
        "status": l.status,
        "performed_by": l.performed_by,
    }


@router.get("/audit/deployments")
def deployment_logs(_=Depends(deps.viewer)):
    return [_log_out(l) for l in AuditService.get_all_logs()]


@router.get("/audit/deployments.csv")
def deployment_logs_csv(_=Depends(deps.viewer)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Log ID", "Timestamp (UTC)", "Ticket ID", "Device ID", "Target Hostname", "Vendor", "SHA-256", "Status", "Performed By"])
    for l in AuditService.get_all_logs():
        cells = [l.id, l.timestamp.isoformat() if l.timestamp else "", l.service_order_id or "", l.device_id or "",
                 l.target_hostname, l.vendor, l.sha256_hash, l.status, l.performed_by or ""]
        # neutralise spreadsheet formula injection
        w.writerow([("'" + str(c)) if str(c)[:1] in ("=", "+", "-", "@") else c for c in cells])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="rcpt-audit.csv"'})


@router.get("/snapshots")
def snapshots(device_id: int | None = None, _=Depends(deps.operator)):
    snaps = BackupService.get_snapshots_for_device(device_id) if device_id else BackupService.get_all_snapshots()
    return [
        {"id": s.id, "created_at": s.created_at.isoformat() if s.created_at else None, "device_id": s.device_id,
         "target_hostname": s.target_hostname, "vendor": s.vendor, "sha256_hash": s.sha256_hash}
        for s in snaps
    ]


@router.get("/snapshots/{snapshot_id}")
def snapshot(snapshot_id: int, _=Depends(deps.operator)):
    with SessionLocal() as db:
        s = db.get(ConfigSnapshot, snapshot_id)
        if not s:
            raise HTTPException(404, "Not found.")
        return {"id": s.id, "target_hostname": s.target_hostname, "sha256_hash": s.sha256_hash, "config_text": s.config_text}


# --------------------------------------------------------------------------- settings
class SettingsBody(BaseModel):
    ssh_username: str = Field(min_length=1, max_length=64)
    ssh_port: int = Field(ge=1, le=65535)
    default_subnet: str
    timeout_seconds: int = Field(ge=1, le=300)
    ssh_trust_first_use: bool = False

    @field_validator("ssh_username")
    @classmethod
    def _u(cls, v):
        return safe_text(v, "SSH username")

    @field_validator("default_subnet")
    @classmethod
    def _s(cls, v):
        return _scan_network(v)


SETTINGS_KEYS = ("ssh_username", "ssh_port", "default_subnet", "timeout_seconds", "ssh_trust_first_use")


@router.get("/settings")
def get_settings(_=Depends(deps.viewer)):
    cfg = ConfigService.load_config()
    return {k: cfg.get(k) for k in SETTINGS_KEYS}


@router.put("/settings")
def put_settings(body: SettingsBody, request: Request, user=Depends(deps.admin)):
    cfg = ConfigService.load_config()
    was_trusting = bool(cfg.get("ssh_trust_first_use"))
    cfg.update(body.model_dump())
    if not ConfigService.save_config(cfg):
        raise HTTPException(500, "Could not write config.json.")
    if body.ssh_trust_first_use != was_trusting:  # security-relevant: keep a record of who changed it
        deps.record_event(user.username, "ssh_trust_first_use_" + ("enabled" if body.ssh_trust_first_use else "disabled"),
                          deps.client_ip(request))
    return body.model_dump()
