from rcpt.database.connection import SessionLocal
from rcpt.core.models.entities import Customer

class CustomerService:
    @staticmethod
    def create_customer(name: str, email: str, company: str = ""):
        with SessionLocal() as db:
            customer = Customer(name=name, email=email, company=company)
            db.add(customer)
            db.commit()
            db.refresh(customer)
            return customer

    @staticmethod
    def add_customer(name: str, email: str, company: str = ""):
        return CustomerService.create_customer(name=name, email=email, company=company)

    @staticmethod
    def update_customer(customer_id: int, name: str, email: str, company: str | None = None):
        with SessionLocal() as db:
            cust = db.query(Customer).filter(Customer.id == customer_id).first()
            if not cust:
                return None
            cust.name = name
            cust.email = email
            if company is not None:
                cust.company = company
            db.commit()
            db.refresh(cust)
            return cust

    @staticmethod
    def get_all_customers():
        with SessionLocal() as db:
            return db.query(Customer).all()

    @staticmethod
    def delete_customer(customer_id: int):
        with SessionLocal() as db:
            cust = db.query(Customer).filter(Customer.id == customer_id).first()
            if cust:
                db.delete(cust)
                db.commit()
                return True
            return False