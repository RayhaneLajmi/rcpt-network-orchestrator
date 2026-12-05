from rcpt.database.connection import SessionLocal
from rcpt.core.models.entities import Device

class DeviceService:
    @staticmethod
    def register_device(hostname: str, ip_address: str, vendor: str, customer_id: int = None):
        with SessionLocal() as db:
            existing = db.query(Device).filter(
                (Device.hostname == hostname) | (Device.ip_address == ip_address)
            ).first()
            if existing:
                existing.hostname = hostname
                existing.ip_address = ip_address
                existing.vendor = vendor
                if customer_id is not None:
                    existing.customer_id = customer_id
                db.commit()
                db.refresh(existing)
                return existing

            new_device = Device(
                hostname=hostname,
                ip_address=ip_address,
                vendor=vendor,
                customer_id=customer_id,
                is_online=False
            )
            db.add(new_device)
            db.commit()
            db.refresh(new_device)
            return new_device

    @staticmethod
    def add_device(hostname: str, ip_address: str, vendor: str, customer_id: int = None):
        return DeviceService.register_device(hostname, ip_address, vendor, customer_id)

    @staticmethod
    def update_device(device_id: int, hostname: str, ip_address: str, vendor: str, customer_id: int = None):
        with SessionLocal() as db:
            dev = db.query(Device).filter(Device.id == device_id).first()
            if not dev:
                return None
            dev.hostname = hostname
            dev.ip_address = ip_address
            dev.vendor = vendor
            dev.customer_id = customer_id
            db.commit()
            db.refresh(dev)
            return dev

    @staticmethod
    def get_all_devices():
        with SessionLocal() as db:
            return db.query(Device).all()

    @staticmethod
    def update_online_status(device_id: int, is_online: bool):
        with SessionLocal() as db:
            device = db.query(Device).filter(Device.id == device_id).first()
            if device:
                device.is_online = is_online
                db.commit()

    @staticmethod
    def delete_device(device_id: int):
        with SessionLocal() as db:
            dev = db.query(Device).filter(Device.id == device_id).first()
            if dev:
                db.delete(dev)
                db.commit()
                return True
            return False