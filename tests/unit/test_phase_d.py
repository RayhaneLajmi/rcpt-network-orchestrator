import socket
import threading
from pathlib import Path
from rcpt.services.backup_service import BackupService
from rcpt.services.ping_service import PingService
from rcpt.services.device_service import DeviceService


def test_persistent_config_snapshot_backup(tmp_path: Path):
    dev = DeviceService.register_device("RTR-BACKUP-01", "10.255.1.1", "cisco_ios")
    try:
        sample_cfg = "hostname RTR-BACKUP-01\ninterface GigabitEthernet0/1\n ip address 10.255.1.1 255.255.255.0\n"
        snap = BackupService.save_snapshot(
            target_hostname=dev.hostname,
            vendor=dev.vendor,
            config_text=sample_cfg,
            device_id=dev.id,
            backup_dir=tmp_path,
        )
        assert snap.id is not None
        assert Path(snap.file_path).exists()
        assert Path(snap.file_path).read_text(encoding="utf-8") == sample_cfg

        history = BackupService.get_snapshots_for_device(device_id=dev.id)
        assert any(item.id == snap.id for item in history)
    finally:
        DeviceService.delete_device(dev.id)


def test_dual_tcp_reachability_probe():
    # Spin up an ephemeral local TCP listener simulating an SSH management socket
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    ephemeral_port = srv.getsockname()[1]

    def _accept_once():
        try:
            conn, _ = srv.accept()
            conn.close()
        except OSError:
            pass

    t = threading.Thread(target=_accept_once, daemon=True)
    t.start()
    try:
        probe_up = PingService.probe_device(9991, "127.0.0.1", ssh_port=ephemeral_port)
        assert probe_up["is_online"] is True
        assert probe_up["ssh_ready"] is True
        assert "SSH Ready" in probe_up["detail"]

        probe_down = PingService.probe_device(9992, "127.0.0.1", ssh_port=59997)
        assert probe_down["ssh_ready"] is False
    finally:
        srv.close()