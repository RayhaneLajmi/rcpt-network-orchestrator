from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QPushButton, QTextEdit, QMessageBox,
    QLineEdit, QSpinBox, QGroupBox, QFormLayout, QGridLayout, QSplitter, QTabWidget, QSizePolicy
)
from PySide6.QtCore import Qt, QThread, Signal
from rcpt.services.device_service import DeviceService
from rcpt.services.audit_service import AuditService
from rcpt.services.ssh_service import SSHService
from rcpt.services.template_service import TemplateService
from rcpt.services.diff_service import DiffService
from rcpt.services.ipam_service import IPAMService


class ConfigFetchWorker(QThread):
    fetched_signal = Signal(str, bool, str)

    def __init__(self, host: str, port: int, username: str, password: str, vendor: str):
        super().__init__()
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.vendor = vendor

    def run(self):
        try:
            ok, config_text = SSHService.fetch_running_config(
                self.host, self.port, self.username, self.password, self.vendor
            )
            self.fetched_signal.emit(self.host, ok, config_text)
        except Exception as e:
            self.fetched_signal.emit(self.host, False, f"! Config fetch error ({self.host}:{self.port}): {type(e).__name__}: {e}")


class DeploymentWorker(QThread):
    finished_signal = Signal(bool, str, bool, object)

    def __init__(self, host, port, username, password, commands, vendor, hostname, order_id=None):
        super().__init__()
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.commands = commands
        self.vendor = vendor
        self.hostname = hostname
        self.order_id = order_id

    def run(self):
        try:
            if self.order_id:
                OrderService.update_order_status(self.order_id, "In Progress")

            success, console_out, rollback_triggered, _ = SSHService.execute_with_rollback(
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                config_commands=self.commands,
                vendor=self.vendor,
                hostname=self.hostname,
            )

            status_str = "SUCCESS" if success else ("ROLLBACK_EXECUTED" if rollback_triggered else "FAILED")

            if self.order_id:
                final_ticket_status = "Deployed" if success else ("Rolled Back" if rollback_triggered else "Failed")
                OrderService.update_order_status(self.order_id, final_ticket_status)

            log_entry = AuditService.log_deployment(
                target_hostname=self.hostname,
                vendor=self.vendor,
                config_content=self.commands,
                status=status_str,
                service_order_id=self.order_id,
            )
            self.finished_signal.emit(success, console_out, rollback_triggered, log_entry)
        except Exception as e:
            err_msg = f"[CRITICAL ERROR] Worker failed unexpectedly: {e}"
            if self.order_id:
                OrderService.update_order_status(self.order_id, "Failed")
            log_entry = AuditService.log_deployment(
                target_hostname=self.hostname,
                vendor=self.vendor,
                config_content=self.commands,
                status="ROLLBACK_FAILED",
                service_order_id=self.order_id,
            )
            self.finished_signal.emit(False, err_msg, True, log_entry)


class DeploymentView(QWidget):
    def __init__(self):
        super().__init__()
        self.worker: DeploymentWorker | None = None
        self.fetch_worker: ConfigFetchWorker | None = None
        self._active_workers: list[QThread] = []
        self.running_config_cache = ""
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel("Automated Provisioning, Visual Diff, Auto-Rollback & IPAM")
        title.setStyleSheet("font-size: 20px; font-weight: bold; font-family: 'Bahnschrift', sans-serif;")
        layout.addWidget(title)
        layout.addSpacing(10)

        conn_group = QGroupBox("Target Device & Deployment Authorization")
        conn_group.setStyleSheet("QGroupBox { color: #cccccc; font-weight: bold; border: 1px solid #647a9e; margin-top: 4px; padding: 10px; }")
        conn_layout = QHBoxLayout(conn_group)

        self.template_combo = QComboBox()
        self.template_combo.addItem("Interface & VLAN Setup", "interface")
        self.template_combo.addItem("OSPF Dynamic Routing", "ospf")
        self.template_combo.addItem("BGP External Peering", "bgp")
        self.template_combo.addItem("Custom / Raw CLI", "custom")
        self.template_combo.currentIndexChanged.connect(self.generate_preview)

        self.device_combo = QComboBox()
        self.device_combo.currentIndexChanged.connect(self.on_device_changed)

        self.port_input = QSpinBox()
        self.port_input.setRange(1, 115200)
        self.port_input.setValue(22)
        self.port_input.setToolTip("SSH Port (22) or Serial Baud Rate (9600)")

        self.username_input = QLineEdit("admin")

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("SSH Password")

        conn_layout.addWidget(QLabel("Template:"))
        conn_layout.addWidget(self.template_combo)
        conn_layout.addWidget(QLabel("Device:"))
        conn_layout.addWidget(self.device_combo)
        conn_layout.addWidget(QLabel("Port/Baud:"))
        conn_layout.addWidget(self.port_input)
        conn_layout.addWidget(QLabel("User:"))
        conn_layout.addWidget(self.username_input)
        conn_layout.addWidget(QLabel("Pass:"))
        conn_layout.addWidget(self.password_input)
        layout.addWidget(conn_group)
        layout.addSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        param_widget = QWidget()
        param_layout = QFormLayout(param_widget)
        param_layout.setContentsMargins(0, 0, 10, 0)

        self.interface_input = QLineEdit()
        self.interface_input.textChanged.connect(self.generate_preview)

        self.ip_input = QLineEdit()
        self.ip_input.textChanged.connect(self.generate_preview)

        self.netmask_input = QLineEdit()
        self.netmask_input.textChanged.connect(self.generate_preview)

        self.vlan_id_input = QSpinBox()
        self.vlan_id_input.setRange(1, 4094)
        self.vlan_id_input.valueChanged.connect(self.generate_preview)

        self.vlan_name_input = QLineEdit()
        self.vlan_name_input.textChanged.connect(self.generate_preview)

        self.desc_input = QLineEdit()
        self.desc_input.textChanged.connect(self.generate_preview)

        param_layout.addRow(QLabel("<b>Database & IPAM Parameters</b>"))
        param_layout.addRow("Interface:", self.interface_input)
        param_layout.addRow("IP Address:", self.ip_input)
        param_layout.addRow("Subnet Mask:", self.netmask_input)
        param_layout.addRow("VLAN ID:", self.vlan_id_input)
        param_layout.addRow("VLAN Name:", self.vlan_name_input)
        param_layout.addRow("Description:", self.desc_input)

        self.auto_ipam_btn = QPushButton("Auto-Allocate Free IP / VLAN")
        self.auto_ipam_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_ipam_btn.setStyleSheet("background-color: #0c162d; color: #38bdf8; border: 1px solid #38bdf8; padding: 6px 10px; border-radius: 4px; font-weight: bold;")
        self.auto_ipam_btn.clicked.connect(self.allocate_free_ipam)
        param_layout.addRow("", self.auto_ipam_btn)

        splitter.addWidget(param_widget)

        self.tab_widget = QTabWidget()

        self.preview_editor = QTextEdit()
        self.preview_editor.setReadOnly(True)
        self.preview_editor.textChanged.connect(self.on_custom_cli_edited)
        self.preview_editor.setStyleSheet("background-color: #03060f; color: #38bdf8; font-family: Cascadia Code, monospace; padding: 10px; border: none;")

        self.diff_editor = QTextEdit()
        self.diff_editor.setReadOnly(True)
        self.diff_editor.setStyleSheet("background-color: #03060f; font-family: Cascadia Code, monospace; padding: 10px; border: none;")

        self.tab_widget.addTab(self.preview_editor, "Candidate Jinja2 Payload")
        self.tab_widget.addTab(self.diff_editor, "Dry-Run Visual Diff (+ / -)")

        splitter.addWidget(self.tab_widget)
        layout.addWidget(splitter)

        btn_layout = QHBoxLayout()
        self.deploy_btn = QPushButton("Execute Auto-Deployment")
        self.deploy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.deploy_btn.setStyleSheet("background-color: #38bdf8; color: #03060f; font-weight: bold; padding: 12px; border: none; border-radius: 4px;")
        self.deploy_btn.clicked.connect(self.run_deployment)

        self.fast_deploy_btn = QPushButton("1-Click Fast-Track Provisioning")
        self.fast_deploy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fast_deploy_btn.setStyleSheet("background-color: #ff5a36; color: #03060f; font-weight: bold; padding: 12px; border: none; border-radius: 4px;")
        self.fast_deploy_btn.clicked.connect(self.run_fast_deploy)

        btn_layout.addWidget(self.deploy_btn)
        btn_layout.addWidget(self.fast_deploy_btn)
        layout.addLayout(btn_layout)

        self.console_output = QTextEdit()
        self.console_output.setReadOnly(True)
        self.console_output.setStyleSheet("background-color: #03060f; color: #ffffff; font-family: Cascadia Code, monospace; border: 1px solid #647a9e; border-radius: 4px; padding: 8px;")
        self.console_output.setFixedHeight(110)
        layout.addWidget(self.console_output)

        self.load_options()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_options()

    def load_options(self):
        prev_dev = self.device_combo.currentData()
        prev_dev_id = getattr(prev_dev, "id", None)
        already_initialized = self.device_combo.count() > 0 and prev_dev is not None

        self.device_combo.blockSignals(True)
        self.device_combo.clear()

        try:
            devices = DeviceService.get_all_devices()
            if devices:
                for idx, d in enumerate(devices):
                    self.device_combo.addItem(f"{d.hostname} ({d.ip_address} - {d.vendor})", d)
                    if prev_dev_id is not None and d.id == prev_dev_id:
                        self.device_combo.setCurrentIndex(idx)
            else:
                self.device_combo.addItem("No Registered Devices Found", None)
        except Exception as e:
            print(f"Failed to load devices: {e}")

        self.device_combo.blockSignals(False)
        if not already_initialized:
            self.on_order_changed()

    def _track_worker(self, worker: QThread):
        self._active_workers.append(worker)
        def _cleanup():
            if worker in self._active_workers:
                self._active_workers.remove(worker)
            worker.deleteLater()
        worker.finished.connect(_cleanup)

    def allocate_free_ipam(self):
        import ipaddress, random, re
        from rcpt.database.connection import SessionLocal
        from rcpt.core.models.entities import ServiceOrder, Device

        device = self.device_combo.currentData()
        running_cfg = getattr(self, "running_config_cache", "") or ""
        current_ip = self.ip_input.text().strip()
        current_vlan = self.vlan_id_input.value()

        with SessionLocal() as db:
            devices = db.query(Device).all()
            orders = db.query(ServiceOrder).all()

        used_ips = {str(d.ip_address).strip() for d in devices if d.ip_address}
        used_vlans = set()
        for o in orders:
            if o.status not in IPAMService.ACTIVE_STATUSES:
                continue
            if o.target_ip:
                used_ips.add(str(o.target_ip).strip())
            if o.vlan_id is not None:
                if device is None or o.device_id in (None, device.id):
                    used_vlans.add(int(o.vlan_id))

        if current_ip:
            used_ips.add(current_ip)
        if current_vlan:
            used_vlans.add(int(current_vlan))

        free_vlans = [v for v in range(100, 4095) if v not in used_vlans]
        if not free_vlans:
            QMessageBox.warning(self, "IPAM Pool Exhausted", "No free VLANs (100-4094) remain in database.")
            return
        free_vlan = random.choice(free_vlans)

        pools = [
            f"10.{random.randint(10, 250)}.{random.randint(1, 254)}.0/{random.choice([24, 25, 26, 27, 28, 29, 30])}",
            f"172.{random.randint(16, 31)}.{random.randint(1, 254)}.0/{random.choice([24, 25, 26, 27, 28, 29, 30])}",
            f"192.168.{random.randint(10, 250)}.0/{random.choice([24, 25, 26, 27, 28, 29, 30])}",
        ]
        random.shuffle(pools)

        free_ip = None
        free_mask = None
        for cidr in pools:
            net = ipaddress.IPv4Network(cidr, strict=False)
            candidates = [
                str(h) for h in net.hosts()
                if str(h) not in used_ips
                and not re.search(rf"(?<![0-9.]){re.escape(str(h))}(?![0-9.])", running_cfg)
            ]
            if candidates:
                free_ip = random.choice(candidates)
                free_mask = str(net.netmask)
                break

        if not free_ip or not free_mask:
            QMessageBox.warning(self, "IPAM Pool Exhausted", "Could not find a free IP in generated subnets.")
            return

        self.ip_input.setText(free_ip)
        self.netmask_input.setText(free_mask)
        self.vlan_id_input.setValue(free_vlan)
        self.vlan_name_input.setText(f"VLAN_{free_vlan}_AUTO")
        self.generate_preview()

    def on_device_changed(self):
        device = self.device_combo.currentData()
        if device:
            if str(device.ip_address).upper().startswith("COM"):
                self.port_input.setValue(9600)
            elif self.port_input.value() == 9600:
                self.port_input.setValue(22)

            self.running_config_cache = f"! Fetching baseline config from {device.ip_address}..."
            self.fetch_worker = ConfigFetchWorker(
                device.ip_address,
                self.port_input.value(),
                self.username_input.text().strip(),
                self.password_input.text(),
                device.vendor,
            )
            self._track_worker(self.fetch_worker)
            self.fetch_worker.fetched_signal.connect(self.on_running_config_fetched)
            self.fetch_worker.start()
        self.generate_preview()

    def on_running_config_fetched(self, host: str, ok: bool, config_text: str):
        current = self.device_combo.currentData()
        if current and current.ip_address == host:
            self.running_config_cache = config_text
            self.generate_preview()

    def on_order_changed(self):
        order = None
        if order:
            self.interface_input.setText(order.interface_name or "GigabitEthernet0/1")

            if not order.target_ip or not order.vlan_id:
                auto_ip, auto_mask, auto_vlan = IPAMService.allocate_next_subnet_and_vlan()
                self.ip_input.setText(auto_ip)
                self.netmask_input.setText(auto_mask)
                self.vlan_id_input.setValue(auto_vlan)
                self.vlan_name_input.setText(f"VLAN_{auto_vlan}_AUTO")
            else:
                self.ip_input.setText(order.target_ip)
                self.netmask_input.setText(order.subnet_mask or "255.255.255.0")
                self.vlan_id_input.setValue(order.vlan_id)
                self.vlan_name_input.setText(order.vlan_name or "DATA_VLAN")

            self.desc_input.setText(order.title or "Service Order Provisioning")

            if order.device_id:
                for i in range(self.device_combo.count()):
                    dev = self.device_combo.itemData(i)
                    if dev and dev.id == order.device_id:
                        self.device_combo.setCurrentIndex(i)
                        break
        else:
            self.interface_input.setText("GigabitEthernet0/1")
            try:
                auto_ip, auto_mask, auto_vlan = IPAMService.allocate_next_subnet_and_vlan()
                self.ip_input.setText(auto_ip)
                self.netmask_input.setText(auto_mask)
                self.vlan_id_input.setValue(auto_vlan)
                self.vlan_name_input.setText(f"VLAN_{auto_vlan}_DIRECT")
            except Exception:
                self.ip_input.setText("172.16.100.1")
                self.netmask_input.setText("255.255.255.0")
                self.vlan_id_input.setValue(100)
                self.vlan_name_input.setText("VLAN_100_DIRECT")
            self.desc_input.setText("Direct Router Provisioning")
        self.on_device_changed()

    def generate_preview(self):
        device = self.device_combo.currentData()
        if not device:
            self.preview_editor.setPlainText("# No target device selected.")
            self.diff_editor.setHtml("<pre style='color:#777;'>No target device selected.</pre>")
            return

        template_type = self.template_combo.currentData()
        is_custom = template_type == "custom"
        self.preview_editor.setReadOnly(not is_custom)
        if hasattr(self, "tab_widget"):
            self.tab_widget.setTabText(0, "Custom / Raw CLI Commands" if is_custom else "Candidate Jinja2 Payload")

        if is_custom:
            current_txt = self.preview_editor.toPlainText()
            if not current_txt.strip() or current_txt.startswith("#"):
                self.preview_editor.blockSignals(True)
                self.preview_editor.setPlainText("! Enter raw router CLI commands below (one per line)\n")
                self.preview_editor.blockSignals(False)
            self.on_custom_cli_edited()
            return

        ip_str = self.ip_input.text().strip()
        mask_str = self.netmask_input.text().strip()

        is_valid, cidr, err_msg = TemplateService.validate_and_parse_network(ip_str, mask_str)
        if not is_valid:
            self.preview_editor.setPlainText(f"# [VALIDATION ERROR]\n# {err_msg}")
            self.diff_editor.setHtml(f"<pre style='color:red;'>{err_msg}</pre>")
            return

        context = {
            "hostname": device.hostname,
            "interface_name": self.interface_input.text().strip(),
            "ip_address": ip_str,
            "netmask": mask_str,
            "cidr": cidr,
            "vlan_id": self.vlan_id_input.value(),
            "vlan_name": self.vlan_name_input.text().strip(),
            "description": self.desc_input.text().strip(),
        }

        rendered_cli = TemplateService.render_config(device.vendor, context, template_type)
        self.preview_editor.setPlainText(rendered_cli)

        html_diff = DiffService.generate_html_diff(self.running_config_cache, rendered_cli)
        self.diff_editor.setHtml(html_diff)

    def run_fast_deploy(self):
        self.generate_preview()
        self.run_deployment()

    def run_deployment(self):
        device = self.device_combo.currentData()
        if not device:
            QMessageBox.warning(self, "Deployment Error", "Please select a valid target device.")
            return

        commands = self.preview_editor.toPlainText().strip()
        effective_lines = [ln for ln in commands.splitlines() if ln.strip() and not ln.strip().startswith("!")]
        if not effective_lines or commands.startswith("#"):
            QMessageBox.warning(self, "Deployment Error", "Generated CLI payload is invalid or contains validation errors.")
            return

        username = self.username_input.text().strip()
        password = self.password_input.text()
        port = self.port_input.value()
        order_data = None
        order_id = order_data.id if order_data else None

        if not username and not str(device.ip_address).upper().startswith("COM"):
            QMessageBox.warning(self, "Validation Error", "SSH Username is required.")
            return

        self.deploy_btn.setEnabled(False)
        self.fast_deploy_btn.setEnabled(False)
        self.console_output.clear()
        self.console_output.append(f"[INFO] Launching Automated Deployment to {device.hostname} ({device.ip_address})...")

        self.worker = DeploymentWorker(
            host=device.ip_address,
            port=port,
            username=username,
            password=password,
            commands=commands,
            vendor=device.vendor,
            hostname=device.hostname,
            order_id=order_id,
        )
        self._track_worker(self.worker)
        self.worker.finished_signal.connect(self.on_deployment_finished, Qt.ConnectionType.QueuedConnection)
        self.worker.start()

    def on_deployment_finished(self, success, console_out, rollback_triggered, log_entry):
        self.deploy_btn.setEnabled(True)
        self.fast_deploy_btn.setEnabled(True)
        self.console_output.append(console_out)

        if success:
            self.console_output.append("\n[SUCCESS] Configuration successfully rendered & pushed to device. Ticket updated to Deployed.")
        elif rollback_triggered:
            self.console_output.append("\n[ALERT] Failure encountered during execution. Automated rollback executed. Ticket updated to Rolled Back.")
        else:
            self.console_output.append("\n[WARN] Execution output recorded.")

        ticket_label = f"#{log_entry.service_order_id}" if log_entry.service_order_id else "Direct Push (None)"
        self.console_output.append(f"[AUDIT LOGGED] Ticket: {ticket_label} | Status: {log_entry.status} | SHA256: {log_entry.sha256_hash}")

    def shutdown_workers(self):
        for w in list(self._active_workers):
            if w.isRunning():
                w.quit()
                w.wait(2000)

    def on_custom_cli_edited(self):
        if self.template_combo.currentData() != "custom":
            return
        raw_cli = self.preview_editor.toPlainText()
        html_diff = DiffService.generate_html_diff(self.running_config_cache, raw_cli)
        self.diff_editor.setHtml(html_diff)



