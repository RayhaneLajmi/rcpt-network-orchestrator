from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QFrame, QGridLayout, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from rcpt.services.customer_service import CustomerService
from rcpt.services.device_service import DeviceService
from rcpt.services.inventory_service import InventoryService
from rcpt.services.backup_service import BackupService
from rcpt.services.audit_service import AuditService

class KPICard(QFrame):
    def __init__(self, title: str, value: str = "0"):
        super().__init__()
        self.setObjectName("CyberKPICard")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(6)
        
        self.title_label = QLabel(title.upper())
        self.title_label.setStyleSheet("color: #647a9e; font-size: 10px; font-weight: bold; letter-spacing: 1.5px;")
        
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet("color: #ffffff; font-size: 28px; font-weight: bold;")
        
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, val: str):
        self.value_label.setText(val)

class DashboardView(QWidget):
    def __init__(self, on_navigate_callback=None):
        super().__init__()
        self.on_navigate_callback = on_navigate_callback
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(0)

        # Header Section
        header_box = QHBoxLayout()
        title_vbox = QVBoxLayout()
        title = QLabel("RCPT // DASHBOARD")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #38bdf8; letter-spacing: 2px;")
        
        subtitle = QLabel("NETWORK TELEMETRY & SYSTEM METRICS")
        subtitle.setStyleSheet("font-size: 10px; color: #647a9e; font-weight: bold; letter-spacing: 1px;")
        
        title_vbox.addWidget(title)
        title_vbox.addWidget(subtitle)
        
        status_badge = QLabel("SYSTEM ONLINE")
        status_badge.setStyleSheet("""
            border: 1px solid #38bdf8;
            color: #38bdf8;
            font-size: 10px;
            font-weight: bold;
            padding: 4px 10px;
            border-radius: 2px;
        """)
        
        header_box.addLayout(title_vbox)
        header_box.addStretch()
        header_box.addWidget(status_badge)
        
        layout.addLayout(header_box)
        layout.addSpacing(24)

        # KPI Metrics Grid
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)

        self.kpi_customers = KPICard("TOTAL CUSTOMERS", "0")
        self.kpi_devices   = KPICard("REGISTERED DEVICES", "0")
        self.kpi_online    = KPICard("DEVICES ONLINE", "0")
        self.kpi_offline   = KPICard("DEVICES OFFLINE", "0")
        self.kpi_inventory = KPICard("HARDWARE INVENTORY", "0")
        self.kpi_backups   = KPICard("CONFIG BACKUPS", "0")

        kpi_grid.addWidget(self.kpi_customers, 0, 0)
        kpi_grid.addWidget(self.kpi_devices, 0, 1)
        kpi_grid.addWidget(self.kpi_online, 0, 2)
        kpi_grid.addWidget(self.kpi_offline, 1, 0)
        kpi_grid.addWidget(self.kpi_inventory, 1, 1)
        kpi_grid.addWidget(self.kpi_backups, 1, 2)

        layout.addLayout(kpi_grid)
        layout.addSpacing(28)

        # Audit Logs Section Header
        recent_label = QLabel("RECENT DEPLOYMENT AUDIT LOGS")
        recent_label.setStyleSheet("font-size: 11px; font-weight: bold; color: #647a9e; letter-spacing: 1.5px;")
        layout.addWidget(recent_label)
        layout.addSpacing(10)

        # Table
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["TIMESTAMP", "TARGET HOSTNAME", "VENDOR", "SHA-256 HASH"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        layout.addWidget(self.table)

        self.refresh_metrics()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_metrics()

    def refresh_metrics(self):
        try:
            customers = CustomerService.get_all_customers()
            devices = DeviceService.get_all_devices()
            inventory = InventoryService.get_all_items()
            backups = BackupService.get_all_snapshots()
            logs = AuditService.get_all_logs()

            online_count = sum(1 for d in devices if d.is_online)
            offline_count = len(devices) - online_count

            self.kpi_customers.set_value(str(len(customers)))
            self.kpi_devices.set_value(str(len(devices)))
            self.kpi_online.set_value(str(online_count))
            self.kpi_offline.set_value(str(offline_count))
            self.kpi_inventory.set_value(str(len(inventory)))
            self.kpi_backups.set_value(str(len(backups)))

            self.table.setRowCount(0)
            for row, log in enumerate(logs[:5]):
                self.table.insertRow(row)
                time_str = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "N/A"
                
                t_item = QTableWidgetItem(time_str)
                t_item.setForeground(QColor("#647a9e"))
                self.table.setItem(row, 0, t_item)
                
                h_item = QTableWidgetItem(log.target_hostname)
                h_item.setFont(QFont("Cascadia Code", 9, QFont.Bold))
                h_item.setForeground(QColor("#ffffff"))
                self.table.setItem(row, 1, h_item)
                
                v_item = QTableWidgetItem(log.vendor.upper() if log.vendor else "GENERIC")
                v_item.setForeground(QColor("#647a9e"))
                self.table.setItem(row, 2, v_item)
                
                hash_item = QTableWidgetItem(log.sha256_hash)
                hash_item.setFont(QFont("Cascadia Code", 9))
                hash_item.setForeground(QColor("#38bdf8"))
                self.table.setItem(row, 3, hash_item)

        except Exception as e:
            print(f"Failed to refresh Dashboard metrics: {e}")