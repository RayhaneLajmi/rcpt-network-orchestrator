import re
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, 
                               QMessageBox, QHeaderView, QDialog, QFormLayout)
from PySide6.QtCore import Qt
from rcpt.services.customer_service import CustomerService

EMAIL_REGEX = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"

class EditCustomerDialog(QDialog):
    def __init__(self, customer_id, name, email, parent=None):
        super().__init__(parent)
        self.customer_id = customer_id
        self.setWindowTitle("Edit Customer")
        self.setFixedWidth(350)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit(name)
        self.email_input = QLineEdit(email)

        form.addRow("Customer Name:", self.name_input)
        form.addRow("Contact Email:", self.email_input)
        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.setStyleSheet("background-color: #38bdf8; color: white; padding: 6px 14px; font-weight: bold;")
        save_btn.clicked.connect(self.accept)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("background-color: #0c162d; color: white; padding: 6px 14px;")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def get_data(self):
        return self.name_input.text().strip(), self.email_input.text().strip()

class CustomersView(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel("Customer Management")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")
        layout.addWidget(title)
        layout.addSpacing(15)

        form_layout = QHBoxLayout()
        form_layout.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Customer Name")

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Contact Email")

        add_btn = QPushButton("Add Customer")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setStyleSheet("background-color: #38bdf8; color: white; font-weight: bold; padding: 8px 16px; border: none; border-radius: 4px;")
        add_btn.clicked.connect(self.add_customer)

        form_layout.addWidget(self.name_input)
        form_layout.addWidget(self.email_input)
        form_layout.addWidget(add_btn)
        layout.addLayout(form_layout)
        layout.addSpacing(20)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Customer Name", "Contact Email", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 175)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 260)
        layout.addWidget(self.table)

        self.load_customers()

    def load_customers(self):
        self.table.setRowCount(0)
        try:
            customers = CustomerService.get_all_customers()
            for row, c in enumerate(customers):
                self.table.insertRow(row)
                id_item = QTableWidgetItem(str(c.id))
                id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 0, id_item)
                self.table.setItem(row, 1, QTableWidgetItem(c.name))
                self.table.setItem(row, 2, QTableWidgetItem(c.email))

                # Actions Layout Container
                actions_widget = QWidget()
                actions_widget.setStyleSheet("background: transparent; border: none;")
                actions_layout = QHBoxLayout(actions_widget)
                actions_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
                actions_layout.setContentsMargins(4, 2, 4, 2)
                actions_layout.setSpacing(8)



                edit_btn = QPushButton("Edit")
                edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                edit_btn.setFixedSize(64, 28)
                edit_btn.setStyleSheet("QPushButton { background-color: rgba(56, 189, 248, 0.12); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 4px; padding: 0px; font-size: 11px; font-weight: 600; } QPushButton:hover { background-color: #38bdf8; color: #03060f; border: 1px solid #38bdf8; }")
                edit_btn.clicked.connect(lambda _, cust=c: self.edit_customer(cust))

                del_btn = QPushButton("Delete")
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.setFixedSize(68, 28)
                del_btn.setStyleSheet("QPushButton { background-color: rgba(255, 90, 54, 0.12); color: #ff6b4a; border: 1px solid rgba(255, 90, 54, 0.45); border-radius: 4px; padding: 0px; font-size: 11px; font-weight: 600; } QPushButton:hover { background-color: #ff5a36; color: #ffffff; border: 1px solid #ff5a36; }")
                del_btn.clicked.connect(lambda _, cid=c.id: self.delete_customer(cid))

                actions_layout.addWidget(edit_btn)
                actions_layout.addWidget(del_btn)
                self.table.setRowHeight(row, 58)
                self.table.setCellWidget(row, 3, actions_widget)
            self.table.setColumnWidth(3, 165)
        except Exception as e:
            print(f"Failed to load customers: {e}")

    def add_customer(self):
        name = self.name_input.text().strip()
        email = self.email_input.text().strip()

        if len(name) < 2:
            QMessageBox.warning(self, "Validation Error", "Customer name must be at least 2 characters long.")
            return

        if not re.match(EMAIL_REGEX, email):
            QMessageBox.warning(self, "Validation Error", f"'{email}' is not a valid email address.")
            return

        try:
            CustomerService.add_customer(name, email)
            self.name_input.clear()
            self.email_input.clear()
            self.load_customers()
            self.table.setColumnWidth(3, 165)
        except Exception as e:
            QMessageBox.warning(self, "Database Error", f"Could not add customer:\n{e}")

    def edit_customer(self, customer):
        dialog = EditCustomerDialog(customer.id, customer.name, customer.email, self)
        if dialog.exec() == QDialog.Accepted:
            name, email = dialog.get_data()
            if len(name) < 2:
                QMessageBox.warning(self, "Validation Error", "Customer name must be at least 2 characters long.")
                return
            if not re.match(EMAIL_REGEX, email):
                QMessageBox.warning(self, "Validation Error", f"'{email}' is not a valid email address.")
                return

            try:
                CustomerService.update_customer(customer.id, name, email)
                self.load_customers()
                self.table.setColumnWidth(3, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not update customer:\n{e}")

    def delete_customer(self, customer_id: int):
        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete customer ID {customer_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                CustomerService.delete_customer(customer_id)
                self.load_customers()
                self.table.setColumnWidth(3, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not delete customer:\n{e}")
