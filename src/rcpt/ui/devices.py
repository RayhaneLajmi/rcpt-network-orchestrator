import ipaddress
import re
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QComboBox, QTableWidget,
    QTableWidgetItem, QMessageBox, QHeaderView, QDialog, QFormLayout
)
from PySide6.QtCore import Qt, QThread, Signal
from rcpt.services.device_service import DeviceService
from rcpt.services.customer_service import CustomerService
from rcpt.services.discovery_service import DiscoveryService
from rcpt.services.ping_service import PingWorker

HOSTNAME_REGEX = r"^[a-zA-Z0-9.-]{3,}$"
VENDOR_LIST = ["cisco_ios", "juniper_junos", "mikrotik_ros", "arista_eos", "frr"]


import threading
from PySide6.QtCore import QObject
import shiboken6


class _DiscoveryBridge(QObject):
    results_ready = Signal(list, list, str)


class AutoDiscoverDialog(QDialog):
    def __init__(self, customers, parent=None):
        super().__init__(parent)
        self.customers = customers
        self._cancel_event: threading.Event | None = None
        self._bridge = _DiscoveryBridge(self)
        self._bridge.results_ready.connect(self.on_scan_complete, Qt.ConnectionType.QueuedConnection)
        self._initial_scan_started = False
        self.discovered_rows: list[dict] = []
        self.setWindowTitle("Auto-Discover Network & Serial Routers")
        self.setMinimumSize(720, 440)

        layout = QVBoxLayout(self)

        top_bar = QHBoxLayout()
        self.subnet_combo = QComboBox()
        self.subnet_combo.setEditable(True)
        try:
            for net in DiscoveryService.get_local_subnets():
                self.subnet_combo.addItem(net)
        except Exception:
            self.subnet_combo.addItem("192.168.1.0/24")

        self.customer_combo = QComboBox()
        for c in customers:
            self.customer_combo.addItem(f"{c.name} (ID: {c.id})", c.id)

        self.scan_btn = QPushButton("Scan Subnet & COM Ports")
        self.scan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_btn.setStyleSheet(
            "background-color: #38bdf8; color: #03060f; font-weight: bold; padding: 6px 14px; border-radius: 4px;"
        )
        self.scan_btn.clicked.connect(self.start_scan)

        top_bar.addWidget(QLabel("Target Subnet:"))
        top_bar.addWidget(self.subnet_combo)
        top_bar.addWidget(QLabel("Assign Customer:"))
        top_bar.addWidget(self.customer_combo)
        top_bar.addWidget(self.scan_btn)
        layout.addLayout(top_bar)

        self.status_label = QLabel("Ready to scan local Ethernet/Wi-Fi subnets and USB serial adapters.")
        self.status_label.setStyleSheet("color: #38bdf8; padding: 4px 0;")
        layout.addWidget(self.status_label)

        self.results_table = QTableWidget(0, 5)
        self.results_table.setHorizontalHeaderLabels(
            ["Host / COM Port", "Hostname", "Inferred Vendor", "Open Ports / Info", "Action"]
        )
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.results_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.results_table.setColumnWidth(4, 130)
        self.results_table.verticalHeader().setDefaultSectionSize(42)
        self.results_table.verticalHeader().setVisible(False)
        layout.addWidget(self.results_table)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("background-color: #647a9e; color: white; padding: 6px 14px; border-radius: 4px;")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._initial_scan_started:
            self._initial_scan_started = True
            self.start_scan()

    def closeEvent(self, event):
        if self._cancel_event is not None:
            self._cancel_event.set()
        try:
            self._bridge.results_ready.disconnect(self.on_scan_complete)
        except (TypeError, RuntimeError):
            pass
        event.accept()

    def start_scan(self):
        cidr = self.subnet_combo.currentText().strip()
        try:
            ipaddress.IPv4Network(cidr, strict=False)
        except ValueError:
            QMessageBox.warning(self, "Invalid Subnet", f"'{cidr}' is not a valid IPv4 CIDR (e.g., 192.168.1.0/24).")
            return

        if self._cancel_event is not None:
            self._cancel_event.set()

        cancel_evt = threading.Event()
        self._cancel_event = cancel_evt

        self.scan_btn.setEnabled(False)
        self.results_table.setRowCount(0)
        self.status_label.setText(f"Scanning {cidr} (ports 22, 23, 830) and checking USB serial ports...")

        bridge = self._bridge

        def _bg_scan():
            try:
                if cancel_evt.is_set():
                    return
                net_devices = DiscoveryService.scan_subnet(cidr)
                if cancel_evt.is_set():
                    return
                serial_ports = DiscoveryService.scan_serial_ports()
                if not cancel_evt.is_set() and shiboken6.isValid(bridge):
                    bridge.results_ready.emit(net_devices, serial_ports, "")
            except Exception as exc:
                if not cancel_evt.is_set() and shiboken6.isValid(bridge):
                    bridge.results_ready.emit([], [], f"{type(exc).__name__}: {exc}")

        threading.Thread(target=_bg_scan, daemon=True).start()

    def on_scan_complete(self, net_devices: list, serial_ports: list, error_msg: str):
        if not shiboken6.isValid(self):
            return
        self.scan_btn.setEnabled(True)
        if error_msg:
            self.status_label.setText(f"Scan error: {error_msg}")
            return

        self.discovered_rows = []

        for dev in net_devices:
            self.discovered_rows.append({
                "target": dev["ip_address"],
                "hostname": dev["hostname"],
                "vendor": dev["inferred_vendor"],
                "info": f"Ports {dev['open_ports']} | {dev['banner'][:40]}",
            })

        for sp in serial_ports:
            port_name = sp["port"]
            self.discovered_rows.append({
                "target": port_name,
                "hostname": f"console-{port_name.lower()}",
                "vendor": "cisco_ios",
                "info": f"Serial Console ({sp['description'][:40]})",
            })

        self.status_label.setText(
            f"Scan complete: {len(net_devices)} network host(s) and {len(serial_ports)} serial port(s) detected."
        )
        self.populate_table()

    def populate_table(self):
        self.results_table.setRowCount(0)
        for row, item in enumerate(self.discovered_rows):
            self.results_table.insertRow(row)
            self.results_table.setItem(row, 0, QTableWidgetItem(item["target"]))
            self.results_table.setItem(row, 1, QTableWidgetItem(item["hostname"]))
            self.results_table.setItem(row, 2, QTableWidgetItem(item["vendor"]))
            self.results_table.setItem(row, 3, QTableWidgetItem(item["info"]))

            import_btn = QPushButton("Import")
            import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            import_btn.setStyleSheet(
                "background-color: #38bdf8; color: #03060f; border: none; border-radius: 3px; padding: 4px 10px; font-weight: bold;"
            )
            import_btn.clicked.connect(lambda _, entry=item, btn=import_btn: self.import_device(entry, btn))
            self.results_table.setRowHeight(row, 54)
            self.results_table.setCellWidget(row, 4, import_btn)

    def import_device(self, entry: dict, button: QPushButton):
        customer_id = self.customer_combo.currentData()
        if customer_id is None:
            QMessageBox.warning(self, "Customer Required", "Create a customer under the Customers tab before importing.")
            return
        try:
            DeviceService.register_device(entry["hostname"], entry["target"], entry["vendor"], customer_id)
            button.setText("Imported")
            button.setEnabled(False)
            button.setStyleSheet("background-color: #647a9e; color: white; border: none; border-radius: 3px; padding: 4px 10px;")
        except Exception as e:
            QMessageBox.warning(self, "Import Error", f"Could not import {entry['target']}:\n{e}")


class EditDeviceDialog(QDialog):
    def __init__(self, device, customers, parent=None):
        super().__init__(parent)
        self.device = device
        self.setWindowTitle("Edit Device")
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.hostname_input = QLineEdit(device.hostname)
        self.ip_input = QLineEdit(device.ip_address)

        self.vendor_combo = QComboBox()
        self.vendor_combo.addItems(VENDOR_LIST)
        self.vendor_combo.setCurrentText(device.vendor)

        self.customer_combo = QComboBox()
        for c in customers:
            self.customer_combo.addItem(f"{c.name} (ID: {c.id})", c.id)
            if c.id == device.customer_id:
                self.customer_combo.setCurrentText(f"{c.name} (ID: {c.id})")

        form.addRow("Hostname:", self.hostname_input)
        form.addRow("IP / COM Port:", self.ip_input)
        form.addRow("Vendor:", self.vendor_combo)
        form.addRow("Assigned Customer:", self.customer_combo)
        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.setStyleSheet("background-color: #38bdf8; color: #03060f; padding: 6px 14px; font-weight: bold;")
        save_btn.clicked.connect(self.accept)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("background-color: #647a9e; color: white; padding: 6px 14px;")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def get_data(self):
        return (
            self.hostname_input.text().strip(),
            self.ip_input.text().strip(),
            self.vendor_combo.currentText(),
            self.customer_combo.currentData(),
        )


class DeviceBackupsDialog(QDialog):
    def __init__(self, device, parent=None):
        super().__init__(parent)
        self.device = device
        self.setWindowTitle(f"Pre-Change Config Backups ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â {device.hostname}")
        self.setMinimumSize(720, 460)

        layout = QVBoxLayout(self)
        self.snapshots = BackupService.get_snapshots_for_device(device.id, device.hostname)

        top_bar = QHBoxLayout()
        self.snap_combo = QComboBox()
        for s in self.snapshots:
            ts = s.created_at.strftime("%Y-%m-%d %H:%M:%S UTC") if s.created_at else "Unknown"
            self.snap_combo.addItem(f"#{s.id} | {ts} | Ticket #{s.service_order_id or 'N/A'} | SHA256:{s.sha256_hash[:12]}", s)
        self.snap_combo.currentIndexChanged.connect(self.render_selected)

        top_bar.addWidget(QLabel("Snapshot:"))
        top_bar.addWidget(self.snap_combo, stretch=1)
        layout.addLayout(top_bar)

        self.meta_label = QLabel("")
        self.meta_label.setStyleSheet("color: #38bdf8; font-size: 12px;")
        layout.addWidget(self.meta_label)

        self.viewer = QTextEdit()
        self.viewer.setReadOnly(True)
        self.viewer.setStyleSheet("background-color: #03060f; color: #e2e8f0; font-family: Cascadia Code, monospace; padding: 10px;")
        layout.addWidget(self.viewer)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("background-color: #647a9e; color: white; padding: 6px 14px; border-radius: 4px;")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

        self.render_selected()

    def render_selected(self):
        snap = self.snap_combo.currentData()
        if not snap:
            self.meta_label.setText("No pre-change backups captured yet for this device.")
            self.viewer.setPlainText("! Backups are automatically saved before every live configuration deployment.")
            return
        self.meta_label.setText(f"File: {snap.file_path}  |  Full SHA-256: {snap.sha256_hash}")
        self.viewer.setPlainText(snap.config_text or "")


class DevicesView(QWidget):
    def __init__(self):
        super().__init__()
        self.ping_worker = None
        self.init_ui()
        self.start_ping_thread()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        header_row = QHBoxLayout()
        title = QLabel("Registered Network Devices")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")

        discover_btn = QPushButton("Auto-Discover Routers")
        discover_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        discover_btn.setStyleSheet(
            "background-color: #38bdf8; color: #03060f; font-weight: bold; padding: 8px 16px; border: none; border-radius: 4px;"
        )
        discover_btn.clicked.connect(self.open_auto_discover)

        header_row.addWidget(title)
        header_row.addStretch()
        header_row.addWidget(discover_btn)
        layout.addLayout(header_row)
        layout.addSpacing(15)

        form_layout = QHBoxLayout()
        form_layout.setSpacing(10)

        self.hostname_input = QLineEdit()
        self.hostname_input.setPlaceholderText("Hostname (e.g., core-rtr-01)")

        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("IP Address or COM Port (e.g., 192.168.1.1 or COM3)")

        self.vendor_combo = QComboBox()
        self.vendor_combo.addItems(VENDOR_LIST)

        self.customer_combo = QComboBox()

        add_btn = QPushButton("Register Device")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setStyleSheet("background-color: #38bdf8; color: #03060f; font-weight: bold; padding: 8px 16px; border: none; border-radius: 4px;")
        add_btn.clicked.connect(self.register_device)

        form_layout.addWidget(self.hostname_input)
        form_layout.addWidget(self.ip_input)
        form_layout.addWidget(self.vendor_combo)
        form_layout.addWidget(self.customer_combo)
        form_layout.addWidget(add_btn)
        layout.addLayout(form_layout)
        layout.addSpacing(20)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["ID", "Hostname", "IP / Port", "Vendor", "Customer ID", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Fixed)
        self.table.setColumnWidth(6, 175)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(6, QHeaderView.Fixed)
        self.table.setColumnWidth(6, 260)
        layout.addWidget(self.table)

        self.load_customers()
        self.load_devices()

    def open_auto_discover(self):
        customers = CustomerService.get_all_customers()
        if not customers:
            QMessageBox.warning(self, "No Customers Found", "Please create at least one customer under Customers before auto-discovering devices.")
            return
        dialog = AutoDiscoverDialog(customers, self)
        dialog.exec()
        self.load_devices()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_customers()

    def start_ping_thread(self):
        self.ping_worker = PingWorker(interval_seconds=5)
        self.ping_worker.status_updated.connect(self.load_devices)
        self.ping_worker.start()

    def load_customers(self):
        self.customer_combo.clear()
        try:
            customers = CustomerService.get_all_customers()
            if customers:
                for c in customers:
                    self.customer_combo.addItem(f"{c.name} (ID: {c.id})", c.id)
            else:
                self.customer_combo.addItem("No Customer Found", None)
            self.table.setColumnWidth(6, 165)
        except Exception as e:
            print(f"Failed to load customers: {e}")

    def load_devices(self):
        self.table.setRowCount(0)
        try:
            devices = DeviceService.get_all_devices()
            for row, d in enumerate(devices):
                self.table.insertRow(row)
                id_item = QTableWidgetItem(str(d.id))
                id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 0, id_item)

                self.table.setItem(row, 1, QTableWidgetItem(d.hostname))
                self.table.setItem(row, 2, QTableWidgetItem(d.ip_address))
                self.table.setItem(row, 3, QTableWidgetItem(d.vendor))

                cust_item = QTableWidgetItem(str(d.customer_id))
                cust_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 4, cust_item)

                status_text = "ONLINE" if d.is_online else "OFFLINE"
                status_item = QTableWidgetItem(status_text)
                if d.is_online:
                    status_item.setForeground(Qt.GlobalColor.green)
                else:
                    status_item.setForeground(Qt.GlobalColor.red)
                status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 5, status_item)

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
                edit_btn.clicked.connect(lambda _, dev=d: self.edit_device(dev))

                del_btn = QPushButton("Delete")
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.setFixedSize(68, 28)
                del_btn.setStyleSheet("QPushButton { background-color: rgba(255, 90, 54, 0.12); color: #ff6b4a; border: 1px solid rgba(255, 90, 54, 0.45); border-radius: 4px; padding: 0px; font-size: 11px; font-weight: 600; } QPushButton:hover { background-color: #ff5a36; color: #ffffff; border: 1px solid #ff5a36; }")
                del_btn.clicked.connect(lambda _, did=d.id: self.delete_device(did))

                actions_layout.addWidget(edit_btn)
                actions_layout.addWidget(del_btn)
                self.table.setRowHeight(row, 58)
                self.table.setCellWidget(row, 6, actions_widget)
            self.table.setColumnWidth(6, 165)
        except Exception as e:
            print(f"Failed to load devices: {e}")

    @staticmethod
    def _is_valid_target(target: str) -> bool:
        if target.upper().startswith("COM") and target[3:].isdigit():
            return True
        if target.startswith("/dev/tty"):
            return True
        try:
            ipaddress.ip_address(target)
            return True
        except ValueError:
            return False

    def register_device(self):
        hostname = self.hostname_input.text().strip()
        ip = self.ip_input.text().strip()
        vendor = self.vendor_combo.currentText()
        customer_id = self.customer_combo.currentData()

        if not re.match(HOSTNAME_REGEX, hostname):
            QMessageBox.warning(self, "Validation Error", "Hostname must be at least 3 characters and contain only letters, numbers, hyphens, or dots.")
            return

        if not self._is_valid_target(ip):
            QMessageBox.warning(self, "Validation Error", f"'{ip}' is not a valid IP address or serial COM port (e.g., COM3).")
            return

        if customer_id is None:
            QMessageBox.warning(self, "Validation Error", "Please create and select a valid customer first under the Customers tab.")
            return

        try:
            DeviceService.register_device(hostname, ip, vendor, customer_id)
            self.hostname_input.clear()
            self.ip_input.clear()
            self.load_devices()
            self.table.setColumnWidth(6, 165)
        except Exception as e:
            QMessageBox.warning(self, "Database Error", f"Could not register device:\n{e}")

    def edit_device(self, device):
        customers = CustomerService.get_all_customers()
        dialog = EditDeviceDialog(device, customers, self)
        if dialog.exec() == QDialog.Accepted:
            hostname, ip, vendor, customer_id = dialog.get_data()

            if not re.match(HOSTNAME_REGEX, hostname):
                QMessageBox.warning(self, "Validation Error", "Hostname must be at least 3 characters and contain only letters, numbers, hyphens, or dots.")
                return

            if not self._is_valid_target(ip):
                QMessageBox.warning(self, "Validation Error", f"'{ip}' is not a valid IP address or serial COM port.")
                return

            if customer_id is None:
                QMessageBox.warning(self, "Validation Error", "Please select a valid customer.")
                return

            try:
                DeviceService.update_device(device.id, hostname, ip, vendor, customer_id)
                self.load_devices()
                self.table.setColumnWidth(6, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not update device:\n{e}")

    def delete_device(self, device_id: int):
        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete device ID {device_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                DeviceService.delete_device(device_id)
                self.load_devices()
                self.table.setColumnWidth(6, 165)
            except Exception as e:
                QMessageBox.warning(self, "Database Error", f"Could not delete device:\n{e}")

    def probe_now(self):
        PingService.check_all_devices_concurrently()
        self.load_devices()

    def open_backups(self, device):
        dialog = DeviceBackupsDialog(device, self)
        dialog.exec()

    def closeEvent(self, event):
        if self.ping_worker and self.ping_worker.isRunning():
            self.ping_worker.stop()
        event.accept()
