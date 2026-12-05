from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                               QTableWidget, QTableWidgetItem, QPushButton, QFileDialog, QMessageBox)
from PySide6.QtCore import Qt
from rcpt.services.audit_service import AuditService

class AuditLogsView(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        header_layout = QHBoxLayout()
        title = QLabel("Deployment Audit Trail & SHA-256 Hashes")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")
        header_layout.addWidget(title)

        export_btn = QPushButton("Export CSV Report")
        export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_btn.setStyleSheet("background-color: #38bdf8; color: white; font-weight: bold; padding: 8px 16px; border: none; border-radius: 4px;")
        export_btn.clicked.connect(self.export_csv)
        header_layout.addWidget(export_btn, 0, Qt.AlignmentFlag.AlignRight)

        layout.addLayout(header_layout)
        layout.addSpacing(15)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "ID", "Timestamp (UTC)", "Deployment Mode", "Target Hostname", "Vendor", "SHA-256 Digest", "Status"
        ])
        self.table.horizontalHeader().setStretchLastSection(True)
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
                self.table.setItem(row, 0, QTableWidgetItem(str(log.id)))
                
                time_str = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "N/A"
                self.table.setItem(row, 1, QTableWidgetItem(time_str))
                
                ticket_str = f"Ticket #{log.service_order_id}" if log.service_order_id else "Direct Push"
                self.table.setItem(row, 2, QTableWidgetItem(ticket_str))
                
                self.table.setItem(row, 3, QTableWidgetItem(log.target_hostname))
                self.table.setItem(row, 4, QTableWidgetItem(log.vendor))
                self.table.setItem(row, 5, QTableWidgetItem(log.sha256_hash))
                
                status_item = QTableWidgetItem(log.status)
                if log.status == "SUCCESS":
                    status_item.setForeground(Qt.GlobalColor.green)
                else:
                    status_item.setForeground(Qt.GlobalColor.red)
                self.table.setItem(row, 6, status_item)
        except Exception as e:
            print(f"Failed to load logs: {e}")

    def export_csv(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Audit Logs CSV", "rcpt_audit_report.csv", "CSV Files (*.csv)")
        if file_path:
            if AuditService.export_logs_to_csv(file_path):
                QMessageBox.information(self, "Export Successful", f"Audit logs exported cleanly to:\n{file_path}")
            else:
                QMessageBox.warning(self, "Export Failed", "Could not write audit report CSV file.")