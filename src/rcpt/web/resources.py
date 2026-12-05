"""CRUD endpoints for customers, devices, inventory and service orders."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError

from rcpt.core.models.entities import Customer, Device, InventoryItem, ServiceOrder
from rcpt.database.connection import SessionLocal
from rcpt.security.vault import CredentialVault
from rcpt.services.customer_service import CustomerService
from rcpt.services.device_service import DeviceService
from rcpt.services.inventory_service import InventoryService
from rcpt.services.ipam_service import IPAMService
from rcpt.services.order_service import OrderService
from rcpt.web import deps
from rcpt.web.schemas import CustomerIn, DeviceIn, InventoryIn, OrderIn, OrderPatch

router = APIRouter(prefix="/api", tags=["resources"], dependencies=[Depends(deps.csrf_guard)])

NOT_FOUND = HTTPException(404, "Not found.")


def customer_out(c: Customer) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "company": c.company}


def device_out(d: Device) -> dict:
    return {
        "id": d.id,
        "hostname": d.hostname,
        "ip_address": d.ip_address,
        "vendor": d.vendor,
        "is_online": bool(d.is_online),
        "customer_id": d.customer_id,
        "ssh_username": d.ssh_username,
        "ssh_port": d.ssh_port,
        "has_credentials": bool(d.ssh_password_enc),  # the password itself is never returned
    }


def item_out(i: InventoryItem) -> dict:
    return {"id": i.id, "serial_number": i.serial_number, "model_name": i.model_name, "vendor": i.vendor, "status": i.status}


def order_out(o: ServiceOrder) -> dict:
    return {
        "id": o.id,
        "customer_id": o.customer_id,
        "device_id": o.device_id,
        "title": o.title,
        "description": o.description,
        "status": o.status,
        "interface_name": o.interface_name,
        "target_ip": o.target_ip,
        "subnet_mask": o.subnet_mask,
        "vlan_id": o.vlan_id,
        "vlan_name": o.vlan_name,
    }


def _conflict(exc: IntegrityError, what: str) -> HTTPException:
    return HTTPException(409, f"{what} conflicts with an existing record (duplicate value).")


# --------------------------------------------------------------------------- customers
@router.get("/customers")
def list_customers(_=Depends(deps.viewer)):
    return [customer_out(c) for c in CustomerService.get_all_customers()]


@router.post("/customers", status_code=201)
def create_customer(body: CustomerIn, _=Depends(deps.operator)):
    try:
        return customer_out(CustomerService.create_customer(body.name, body.email, body.company or ""))
    except IntegrityError as exc:
        raise _conflict(exc, "Customer email")


@router.put("/customers/{customer_id}")
def update_customer(customer_id: int, body: CustomerIn, _=Depends(deps.operator)):
    try:
        cust = CustomerService.update_customer(customer_id, body.name, body.email, body.company or "")
    except IntegrityError as exc:
        raise _conflict(exc, "Customer email")
    if not cust:
        raise NOT_FOUND
    return customer_out(cust)


@router.delete("/customers/{customer_id}")
def delete_customer(customer_id: int, _=Depends(deps.admin)):
    if not CustomerService.delete_customer(customer_id):
        raise NOT_FOUND
    return {"ok": True}


# --------------------------------------------------------------------------- devices
def _apply_credentials(device_id: int, body: DeviceIn) -> None:
    with SessionLocal() as db:
        dev = db.get(Device, device_id)
        dev.ssh_username = body.ssh_username
        dev.ssh_port = body.ssh_port
        if body.ssh_password:  # empty/None keeps the stored password
            dev.ssh_password_enc = CredentialVault().encrypt(body.ssh_password)
        db.commit()


def _check_customer(customer_id: int | None) -> None:
    if customer_id is None:
        return
    with SessionLocal() as db:
        if not db.get(Customer, customer_id):
            raise HTTPException(422, f"Customer {customer_id} does not exist.")


@router.get("/devices")
def list_devices(_=Depends(deps.viewer)):
    return [device_out(d) for d in DeviceService.get_all_devices()]


@router.post("/devices", status_code=201)
def create_device(body: DeviceIn, _=Depends(deps.operator)):
    _check_customer(body.customer_id)
    try:
        dev = DeviceService.register_device(body.hostname, body.ip_address, body.vendor, body.customer_id)
        _apply_credentials(dev.id, body)
    except IntegrityError as exc:
        raise _conflict(exc, "Device")
    with SessionLocal() as db:
        return device_out(db.get(Device, dev.id))


@router.put("/devices/{device_id}")
def update_device(device_id: int, body: DeviceIn, _=Depends(deps.operator)):
    _check_customer(body.customer_id)
    try:
        dev = DeviceService.update_device(device_id, body.hostname, body.ip_address, body.vendor, body.customer_id)
        if not dev:
            raise NOT_FOUND
        _apply_credentials(device_id, body)
    except IntegrityError as exc:
        raise _conflict(exc, "Device")
    with SessionLocal() as db:
        return device_out(db.get(Device, device_id))


@router.delete("/devices/{device_id}")
def delete_device(device_id: int, _=Depends(deps.admin)):
    if not DeviceService.delete_device(device_id):
        raise NOT_FOUND
    return {"ok": True}


# --------------------------------------------------------------------------- inventory
@router.get("/inventory")
def list_inventory(_=Depends(deps.viewer)):
    return [item_out(i) for i in InventoryService.get_all_items()]


@router.post("/inventory", status_code=201)
def create_item(body: InventoryIn, _=Depends(deps.operator)):
    try:
        return item_out(InventoryService.add_item(body.serial_number, body.model_name, body.vendor, body.status))
    except IntegrityError as exc:
        raise _conflict(exc, "Serial number")


@router.put("/inventory/{item_id}")
def update_item(item_id: int, body: InventoryIn, _=Depends(deps.operator)):
    try:
        ok = InventoryService.update_item(item_id, body.serial_number, body.model_name, body.vendor, body.status)
    except IntegrityError as exc:
        raise _conflict(exc, "Serial number")
    if not ok:
        raise NOT_FOUND
    with SessionLocal() as db:
        return item_out(db.get(InventoryItem, item_id))


@router.delete("/inventory/{item_id}")
def delete_item(item_id: int, _=Depends(deps.admin)):
    if not InventoryService.delete_item(item_id):
        raise NOT_FOUND
    return {"ok": True}


# --------------------------------------------------------------------------- orders / tickets
@router.get("/orders")
def list_orders(_=Depends(deps.viewer)):
    return [order_out(o) for o in OrderService.get_all_orders()]


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, _=Depends(deps.operator)):
    # Refuse a ticket whose IP or VLAN is already reserved by another ticket or device (same rules as Auto-allocate).
    ok, msg = IPAMService.validate_deployment_conflicts(
        body.target_ip, body.subnet_mask, body.vlan_id, body.interface_name, device_id=body.device_id,
    )
    if not ok:
        raise HTTPException(409, msg)
    try:
        return order_out(OrderService.create_order(**body.model_dump()))
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.patch("/orders/{order_id}")
def patch_order(order_id: int, body: OrderPatch, _=Depends(deps.operator)):
    fields = body.model_dump(exclude_unset=True)
    kwargs = {k: v for k, v in fields.items() if k != "device_id"}
    if "device_id" in fields:
        kwargs["device_id"] = fields["device_id"]
    try:
        return order_out(OrderService.update_order(order_id, **kwargs))
    except ValueError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 422, str(exc))


@router.delete("/orders/{order_id}")
def delete_order(order_id: int, _=Depends(deps.admin)):
    try:
        OrderService.delete_order(order_id)
    except ValueError:
        raise NOT_FOUND
    return {"ok": True}
