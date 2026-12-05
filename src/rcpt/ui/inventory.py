from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
                               QPushButton, QComboBox, QTableWidget, QTableWidgetItem, 
                               QMessageBox, QHeaderView, QDialog, QFormLayout)
from PySide6.QtCore import Qt
from rcpt.services.inventory_service import InventoryService

class EditInventoryDialog(QDialog):
    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.item = item
        self.setWindowTitle("Edit Inventory Item")
        self.setFixedWidth(350)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.serial_input = QLineEdit(item.serial_number)

        self.model_input = QLineEdit(item.model_name)

        self.vendor_combo = QComboBox()
        self.vendor_combo.addItems(["Cisco", "Juniper", "Arista", "Generic"])
        self.vendor_combo.setCurrentText(item.vendor)

        self.status_combo = QComboBox()
        self.status_combo.addItems(["In Stock", "Assigned", "Decommissioned"])
        self.status_combo.setCurrentText(item.status)

        form.addRow("Serial Number:", self.serial_input)
        form.addRow("Model Name:", self.model_input)
        form.addRow("Vendor:", self.vendor_combo)
        form.addRow("Status:", self.status_combo)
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
        return (
            self.serial_input.text().strip(),
            self.model_input.text().strip(),
            self.vendor_combo.currentText(),
            self.status_combo.currentText()
        )

class InventoryView(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel("Hardware Inventory Management")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")
        layout.addWidget(title)
        layout.addSpacing(15)

        form_layout = QHBoxLayout()
        form_layout.setSpacing(10)

        self.serial_input = QLineEdit()
        self.serial_input.setPlaceholderText("Serial Number (e.g., SN-994812)")

        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("Model Name (e.g., ISR4451)")

        self.vendor_combo = QComboBox()
        self.vendor_combo.addItems(["Cisco", "Juniper", "Arista", "Generic"])

        self.status_combo = QComboBox()
        self.status_combo.addItems(["In Stock", "Assigned", "Decommissioned"])

        add_btn = QPushButton("Add Hardware")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setStyleSheet("background-color: #38bdf8; color: white; font-weight: bold; padding: 8px 16px; border: none; border-radius: 4px;")
        add_btn.clicked.connect(self.add_item)

        form_layout.addWidget(self.serial_input)
        form_layout.addWidget(self.model_input)
        form_layout.addWidget(self.vendor_combo)
        form_layout.addWidget(self.status_combo)
        form_layout.addWidget(add_btn)
        layout.addLayout(form_layout)
        layout.addSpacing(20)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Serial Number", "Model", "Vendor", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 175)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 260)
        layout.addWidget(self.table)

        self.load_items()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_items()

    def load_items(self):
        self.table.setRowCount(0)
        try:
            items = InventoryService.get_all_items()
            for row, item in enumerate(items):
                self.table.insertRow(row)
                id_item = QTableWidgetItem(str(item.id))
                id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 0, id_item)

                self.table.setItem(row, 1, QTableWidgetItem(item.serial_number))
                self.table.setItem(row, 2, QTableWidgetItem(item.model_name))
                self.table.setItem(row, 3, QTableWidgetItem(item.vendor))
                self.table.setItem(row, 4, QTableWidgetItem(item.status))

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
                edit_btn.clicked.connect(lambda _, itm=item: self.edit_item(itm))

                del_btn = QPushButton("Delete")
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.setFixedSize(68, 28)
                del_btn.setStyleSheet("QPushButton { background-color: rgba(255, 90, 54, 0.12); color: #ff6b4a; border: 1px solid rgba(255, 90, 54, 0.45); border-radius: 4px; padding: 0px; font-size: 11px; font-weight: 600; } QPushButton:hover { background-color: #ff5a36; color: #ffffff; border: 1px solid #ff5a36; }")
                del_btn.clicked.connect(lambda _, iid=item.id: self.delete_item(iid))

                actions_layout.addWidget(edit_btn)
                actions_layout.addWidget(del_btn)
                self.table.setRowHeight(row, 58)
                self.table.setCellWidget(row, 5, actions_widget)
            self.table.setColumnWidth(5, 165)
        except Exception as e:
            print(f"Failed to load inventory: {e}")

    def add_item(self):
        serial = self.serial_input.text().strip()
        model = self.model_input.text().strip()
        vendor = self.vendor_combo.currentText()
        status = self.status_combo.currentText()

        if len(serial) < 3 or len(model) < 2:
            QMessageBox.warning(self, "Validation Error", "Serial Number and Model Name are required.")
            return

        try:
            InventoryService.add_item(serial, model, vendor, status)
            self.serial_input.clear()
            self.model_input.clear()
            self.load_items()
            self.table.setColumnWidth(5, 165)
        except Exception as e:
            QMessageBox.warning(self, "Database Error", f"Could not add inventory item:\n{e}")

    def edit_item(self, item):
        dialog = EditInventoryDialog(item, self)
        if dialog.exec() == QDialog.Accepted:
            serial, model, vendor, status = dialog.get_data()
            if len(serial) < 3 or len(model) < 2:
                QMessageBox.warning(self, "Validation Error", "Serial Number and Model Name are required.")
                return

            try:
                InventoryService.update_item(item.id, serial, model, vendor, status)
                self.load_items()
                self.table.setColumnWidth(5, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not update inventory item:\n{e}")

    def delete_item(self, item_id: int):
        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete item ID {item_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                InventoryService.delete_item(item_id)
                self.load_items()
                self.table.setColumnWidth(5, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not delete item:\n{e}")
