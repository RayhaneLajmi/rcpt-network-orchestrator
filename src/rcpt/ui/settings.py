from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QMessageBox, QFrame, QHBoxLayout
)
from rcpt.services.config_service import ConfigService


class SettingsView(QWidget):

    def __init__(self):
        super().__init__()
        self.init_ui()
        self.load_settings()

    def init_ui(self):
        layout = QVBoxLayout(self)

        title = QLabel("Application & Provisioning Settings")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(title)

        form_frame = QFrame()
        form_frame.setStyleSheet("background-color: #060b19; border-radius: 8px; padding: 16px;")
        form_layout = QFormLayout(form_frame)
        form_layout.setSpacing(14)

        self.ssh_user_input = QLineEdit()
        self.ssh_user_input.setPlaceholderText("Default SSH Username")

        self.ssh_port_input = QSpinBox()
        self.ssh_port_input.setRange(1, 65535)
        self.ssh_port_input.setValue(22)

        self.subnet_input = QLineEdit()
        self.subnet_input.setPlaceholderText("e.g. 192.168.1.0/24")

        self.db_uri_input = QLineEdit()
        self.db_uri_input.setPlaceholderText("sqlite:///rcpt.db")

        self.template_dir_input = QLineEdit()
        self.template_dir_input.setPlaceholderText("templates/")

        self.timeout_input = QSpinBox()
        self.timeout_input.setRange(1, 120)

        form_layout.addRow(QLabel("Default SSH Username:"), self.ssh_user_input)
        form_layout.addRow(QLabel("Default SSH Port:"), self.ssh_port_input)
        form_layout.addRow(QLabel("Default Provisioning Subnet:"), self.subnet_input)
        form_layout.addRow(QLabel("Database URI:"), self.db_uri_input)
        form_layout.addRow(QLabel("Jinja2 Template Dir:"), self.template_dir_input)
        form_layout.addRow(QLabel("Connection Timeout (s):"), self.timeout_input)

        layout.addWidget(form_frame)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.clicked.connect(self.handle_save)

        reset_btn = QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self.load_settings)

        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(reset_btn)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)
        layout.addStretch()

    def load_settings(self):
        cfg = ConfigService.load_config()
        self.ssh_user_input.setText(cfg.get("ssh_username", "admin"))
        self.ssh_port_input.setValue(cfg.get("ssh_port", 22))
        self.subnet_input.setText(cfg.get("default_subnet", "192.168.1.0/24"))
        self.db_uri_input.setText(cfg.get("db_uri", "sqlite:///rcpt.db"))
        self.template_dir_input.setText(cfg.get("template_dir", "templates/"))
        self.timeout_input.setValue(cfg.get("timeout_seconds", 10))

    def handle_save(self):
        new_config = {
            "ssh_username": self.ssh_user_input.text().strip(),
            "ssh_port": self.ssh_port_input.value(),
            "default_subnet": self.subnet_input.text().strip(),
            "db_uri": self.db_uri_input.text().strip(),
            "template_dir": self.template_dir_input.text().strip(),
            "timeout_seconds": self.timeout_input.value()
        }
        if ConfigService.save_config(new_config):
            QMessageBox.information(self, "Success", "Settings saved successfully to config.json!")
        else:
            QMessageBox.critical(self, "Error", "Failed to write configuration file.")