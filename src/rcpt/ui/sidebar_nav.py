from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel
from PySide6.QtCore import Qt, Signal


class SidebarNav(QWidget):
    navigation_requested = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("SidebarNav")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.init_ui()

    def init_ui(self):
        self.setFixedWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        brand_label = QLabel("RCPT // CORE")
        brand_label.setObjectName("SidebarBrand")
        layout.addWidget(brand_label)

        self.buttons = []
        nav_items = [
            ("DASHBOARD", 0),
            ("CUSTOMERS", 1),
            ("DEVICES", 2),
            ("INVENTORY", 3),
            ("DEPLOYMENTS", 4),
            ("AUDIT LOGS", 5),
        ]

        for text, index in nav_items:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, idx=index: self.on_nav_clicked(idx))
            layout.addWidget(btn)
            self.buttons.append((btn, index))

        layout.addStretch()

        if self.buttons:
            self.buttons[0][0].setChecked(True)

    def on_nav_clicked(self, index: int):
        for btn, idx in self.buttons:
            btn.setChecked(idx == index)
        self.navigation_requested.emit(index)
