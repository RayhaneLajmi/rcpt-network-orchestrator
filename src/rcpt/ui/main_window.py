from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QStackedWidget
from PySide6.QtCore import Qt
from rcpt.ui.sidebar_nav import SidebarNav
from rcpt.ui.dashboard import DashboardView
from rcpt.ui.customers import CustomersView
from rcpt.ui.devices import DevicesView
from rcpt.ui.inventory import InventoryView
from rcpt.ui.deployment import DeploymentView
from rcpt.ui.audit_logs import AuditLogsView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RCPT - Enterprise Network Management")
        self.resize(1360, 840)
        self.devices_view = None
        self.create_interface()

    def create_interface(self):
        self.setStyleSheet("""
            QComboBox { min-height: 28px; padding: 3px 26px 3px 8px; }
            QComboBox QAbstractItemView { min-width: 360px; padding: 4px; }
            QPushButton { min-height: 28px; padding: 4px 12px; }
        """)
        main_widget = QWidget()
        self.setCentralWidget(main_widget)

        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = SidebarNav()
        main_layout.addWidget(self.sidebar)

        self.stacked_widget = QStackedWidget()

        self.devices_view = DevicesView()
        self.deployment_view = DeploymentView()

        self.stacked_widget.addWidget(DashboardView())   # 0
        self.stacked_widget.addWidget(CustomersView())   # 1
        self.stacked_widget.addWidget(self.devices_view) # 2
        self.stacked_widget.addWidget(InventoryView())   # 3
        self.stacked_widget.addWidget(self.deployment_view)  # 4
        self.stacked_widget.addWidget(AuditLogsView())   # 5

        main_layout.addWidget(self.stacked_widget)
        self.sidebar.navigation_requested.connect(self.stacked_widget.setCurrentIndex)

    def closeEvent(self, event):
        if self.devices_view and hasattr(self.devices_view, 'ping_worker') and self.devices_view.ping_worker:
            self.devices_view.ping_worker.stop()
        if hasattr(self, 'deployment_view') and self.deployment_view:
            self.deployment_view.shutdown_workers()
        event.accept()
