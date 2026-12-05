from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QHeaderView
from PySide6.QtCore import Qt
from rcpt.services.audit_service import AuditService

class AuditLogsView(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel("Deployment Audit Logs (SHA-256 Verified)")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")
        layout.addWidget(title)
        layout.addSpacing(15)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Timestamp", "Ticket ID", "Target Hostname", "Vendor", "SHA-256 Hash"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        self.load_logs()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_logs()

    def load_logs(self):
        self.table.setRowCount(0)
        try:
            logs = AuditService.get_all_logs()
            for row, log in enumerate(logs):
                self.table.insertRow(row)
                id_item = QTableWidgetItem(str(log.id))
                id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 0, id_item)

                time_str = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "N/A"
                self.table.setItem(row, 1, QTableWidgetItem(time_str))

                ticket_str = f"#{log.service_order_id}" if log.service_order_id else "Unassigned"
                ticket_item = QTableWidgetItem(ticket_str)
                ticket_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 2, ticket_item)

                self.table.setItem(row, 3, QTableWidgetItem(log.target_hostname))
                self.table.setItem(row, 4, QTableWidgetItem(log.vendor))
                self.table.setItem(row, 5, QTableWidgetItem(log.sha256_hash))
        except Exception as e:
            print(f"Failed to load audit logs: {e}")