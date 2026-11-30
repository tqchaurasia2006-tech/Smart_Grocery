
"""Application entry point for Smart Grocery.

Initializes the Qt application framework, connects and initializes the local
SQLite database with strict foreign-key enforcement, instantiates the primary
MainWindow, and starts the event loop.
"""

from pathlib import Path
import sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from database.connection import DatabaseManager
from database.repository import initialize_database
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow


def create_application() -> tuple[QApplication, MainWindow]:
    """Create and configure the QApplication, database engine, and MainWindow instances."""
    # Ensure high-DPI scaling is enabled for Windows 10/11 displays
    app = QApplication(sys.argv)
    app.setApplicationName("Smart Grocery")
    app.setApplicationDisplayName("Smart Grocery")
    app.setOrganizationName("Smart Grocery Systems")

    # Set window and taskbar icon
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    icon_path = base_dir / "assets" / "app_icon.png"
    if not icon_path.exists():
        icon_path = Path(__file__).resolve().parent / "assets" / "app_icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Initialize local SQLite database schema and seed data
    db_manager = DatabaseManager()
    initialize_database(db_manager)

    window = MainWindow(db_manager=db_manager)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))

    return app, window


def main() -> int:
    """Main execution function with offline store owner authentication."""
    app, window = create_application()

    # Support automated test runs via CLI flag (e.g., in CI or automated audits)
    if "--test-run" in sys.argv:
        print("[INFO] Test run mode active: Database and MainWindow successfully initialized.")
        print("[INFO] Automatically exiting after brief verification interval...")
        window.show()
        QTimer.singleShot(600, lambda: (window.close(), app.quit()))
        return app.exec()

    # Offline Store Owner Authentication Gate
    login_dialog = LoginDialog(db_manager=window.db_manager)
    if login_dialog.exec() != LoginDialog.DialogCode.Accepted:
        return 0

    if login_dialog.authenticated_user:
        window.set_current_user(login_dialog.authenticated_user)

    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
