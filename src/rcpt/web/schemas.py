"""Shared request validation helpers (keeps CLI-injection characters out of anything that reaches a template)."""
from __future__ import annotations

import ipaddress
import re

from pydantic import BaseModel, Field, field_validator

from rcpt.services.template_service import TemplateService

SAFE_TEXT_RE = re.compile(r"^[\w .,:/@()#+\-]*$")  # no newlines, quotes, backticks, semicolons
SERIAL_RE = re.compile(r"^(COM\d{1,3}|/dev/tty[\w.]+|/dev/cu\.[\w.\-]+)$", re.IGNORECASE)
DESCRIPTION_MAX = 240  # descriptions are written into router config; IOS interface descriptions cap at 240


def safe_text(value: str | None, label: str = "Value", max_len: int = 120) -> str | None:
    if value is None:
        return value
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"{label} is too long ({len(value)} characters; max {max_len}).")
    if not SAFE_TEXT_RE.match(value):
        raise ValueError(f"{label} contains unsupported characters (allowed: letters, digits, space and . , : / @ ( ) # + - _).")
    return value


def valid_vendor(value: str) -> str:
    if (value or "").strip().lower() not in TemplateService.VENDOR_ALIASES:
        raise ValueError(f"Unsupported vendor '{value}'. Use one of: {', '.join(sorted(set(TemplateService.VENDOR_ALIASES.values())))}.")
    return value.strip().lower()


def valid_management_address(value: str) -> str:
    value = (value or "").strip()
    if SERIAL_RE.match(value):
        return value
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        raise ValueError("Address must be an IPv4 address or a serial port such as COM3 or /dev/ttyUSB0.")
    return value


class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = (v or "").strip()
        if v and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("Invalid email address.")
        return v or None


class DeviceIn(BaseModel):
    hostname: str
    ip_address: str
    vendor: str
    customer_id: int | None = None
    ssh_username: str | None = Field(default=None, max_length=64)
    ssh_port: int | None = Field(default=None, ge=1, le=65535)
    ssh_password: str | None = Field(default=None, max_length=256)  # write-only

    @field_validator("hostname")
    @classmethod
    def _host(cls, v):
        from rcpt.core.validators.network_validator import NetworkValidator
        ok, err = NetworkValidator.validate_hostname(v)
        if not ok:
            raise ValueError(err)
        return v.strip()

    @field_validator("ip_address")
    @classmethod
    def _ip(cls, v):
        return valid_management_address(v)

    @field_validator("vendor")
    @classmethod
    def _vendor(cls, v):
        return valid_vendor(v)

    @field_validator("ssh_username")
    @classmethod
    def _user(cls, v):
        return safe_text(v, "SSH username")


class InventoryIn(BaseModel):
    serial_number: str = Field(min_length=1, max_length=80)
    model_name: str = Field(min_length=1, max_length=120)
    vendor: str = Field(min_length=1, max_length=60)
    status: str = "In Stock"

    @field_validator("serial_number", "model_name", "vendor")
    @classmethod
    def _t(cls, v):
        return safe_text(v)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in ("In Stock", "Assigned", "Decommissioned"):
            raise ValueError("Status must be In Stock, Assigned or Decommissioned.")
        return v


class OrderIn(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""
    customer_id: int | None = None
    device_id: int | None = None
    interface_name: str = "GigabitEthernet0/1"
    target_ip: str = "10.0.0.1"
    subnet_mask: str = "255.255.255.0"
    vlan_id: int = Field(default=100, ge=1, le=4094)
    vlan_name: str = "DATA_VLAN"

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return safe_text(v, "Title", 160)

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return safe_text(v, "Description", DESCRIPTION_MAX)

    @field_validator("vlan_name")
    @classmethod
    def _vlan(cls, v):
        return safe_text(v, "VLAN name", 40)

    @field_validator("interface_name", "target_ip", "subnet_mask")
    @classmethod
    def _strip(cls, v):
        return (v or "").strip()


class OrderPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1)
    description: str | None = None
    customer_id: int | None = None
    device_id: int | None = None
    status: str | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return safe_text(v, "Title", 160)

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return safe_text(v, "Description", DESCRIPTION_MAX)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        allowed = ("Pending", "In Progress", "Deployed", "Completed", "Failed", "Rolled Back", "Cancelled")
        if v is not None and v not in allowed:
            raise ValueError(f"Status must be one of {', '.join(allowed)}.")
        return v
