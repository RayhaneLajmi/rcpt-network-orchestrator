from rcpt.database.connection import SessionLocal
from rcpt.core.models.entities import InventoryItem

class InventoryService:
    @staticmethod
    def get_all_items():
        with SessionLocal() as db:
            return db.query(InventoryItem).all()

    @staticmethod
    def add_item(serial_number: str, model_name: str, vendor: str, status: str = "In Stock"):
        with SessionLocal() as db:
            item = InventoryItem(serial_number=serial_number, model_name=model_name, vendor=vendor, status=status)
            db.add(item)
            db.commit()
            db.refresh(item)
            return item

    @staticmethod
    def update_item(item_id: int, serial_number: str, model_name: str, vendor: str, status: str):
        with SessionLocal() as db:
            item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.serial_number = serial_number
                item.model_name = model_name
                item.vendor = vendor
                item.status = status
                db.commit()
                return True
            return False

    @staticmethod
    def delete_item(item_id: int):
        with SessionLocal() as db:
            item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                db.delete(item)
                db.commit()
                return True
            return False