from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship
from rcpt.database.connection import Base
import datetime


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True)
    company = Column(String)

    devices = relationship("Device", back_populates="customer", cascade="all, delete-orphan")
    orders = relationship("ServiceOrder", back_populates="customer", cascade="all, delete-orphan")


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    hostname = Column(String, unique=True, index=True)
    ip_address = Column(String)
    vendor = Column(String)
    is_online = Column(Boolean, default=False)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True)

    # Per-device management credentials (password is Fernet-encrypted via CredentialVault; never exposed by the API)
    ssh_username = Column(String, nullable=True)
    ssh_port = Column(Integer, nullable=True)
    ssh_password_enc = Column(String, nullable=True)

    customer = relationship("Customer", back_populates="devices")


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    serial_number = Column(String, unique=True, index=True)
    model_name = Column(String)
    vendor = Column(String)
    status = Column(String, default="In Stock")


class ServiceOrder(Base):
    __tablename__ = "service_orders"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True)
    device_id = Column(Integer, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    title = Column(String)
    description = Column(Text)
    status = Column(String, default="Pending")

    interface_name = Column(String, default="GigabitEthernet0/1")
    target_ip = Column(String, default="10.10.10.1")
    subnet_mask = Column(String, default="255.255.255.0")
    vlan_id = Column(Integer, default=100)
    vlan_name = Column(String, default="CLIENT_VLAN")

    customer = relationship("Customer", back_populates="orders")
    device = relationship("Device")
    deployments = relationship("DeploymentLog", back_populates="service_order")


class DeploymentLog(Base):
    __tablename__ = "deployment_logs"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    service_order_id = Column(Integer, ForeignKey("service_orders.id", ondelete="SET NULL"), nullable=True)
    device_id = Column(Integer, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    target_hostname = Column(String, index=True)
    vendor = Column(String)
    sha256_hash = Column(String)
    status = Column(String)
    performed_by = Column(String, nullable=True)

    service_order = relationship("ServiceOrder", back_populates="deployments")
    device = relationship("Device")


class ConfigSnapshot(Base):
    __tablename__ = "config_snapshots"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    device_id = Column(Integer, ForeignKey("devices.id", ondelete="CASCADE"), nullable=True)
    service_order_id = Column(Integer, ForeignKey("service_orders.id", ondelete="SET NULL"), nullable=True)
    target_hostname = Column(String, index=True)
    vendor = Column(String)
    sha256_hash = Column(String)
    file_path = Column(String)
    config_text = Column(Text)

    device = relationship("Device")
    service_order = relationship("ServiceOrder")



class User(Base):
    __tablename__ = "users"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="viewer")  # admin | operator | viewer
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    failed_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    token_version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    last_login_at = Column(DateTime, nullable=True)


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.UTC), index=True)
    username = Column(String, index=True)
    event = Column(String, index=True)
    ip = Column(String, nullable=True)
    detail = Column(Text, nullable=True)
