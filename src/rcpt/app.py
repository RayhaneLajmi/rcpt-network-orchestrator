import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtWidgets import QApplication, QMessageBox
from rcpt.database.connection import init_db
from rcpt.ui.main_window import MainWindow


def get_resource_path(relative_path: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return Path(__file__).resolve().parents[2] / relative_path


def main():
    app = QApplication(sys.argv)

    try:
        init_db()
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Database initialization failed",
            f"RCPT could not initialize its database:\n\n{exc}"
        )
        return

    theme_file = get_resource_path("resources/styles/theme.qss")
    if theme_file.exists():
        app.setStyleSheet(theme_file.read_text(encoding="utf-8"))

    window = MainWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
