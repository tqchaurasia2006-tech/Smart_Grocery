"""Offline Authentication and Initial Store Setup Dialog for Smart Grocery.

Provides an offline login interface, first-time store owner registration,
PBKDF2 credential verification, and session credential management.
"""

from typing import Any
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from database.connection import DatabaseManager
from modules.settings_service import SettingsService


class LoginDialog(QDialog):
    """Modal authentication dialog supporting login and first-time owner account setup."""

    def __init__(self, db_manager: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_manager = db_manager
        self.settings_service = SettingsService(self.db_manager)
        self.authenticated_user: dict[str, Any] | None = None

        self.setWindowTitle("Smart Grocery — Store Authentication")
        self.setFixedWidth(440)
        self.setModal(True)

        self._setup_ui()

        # Check if first-time setup is required
        if self.settings_service.is_first_time_setup():
            self.stacked.setCurrentIndex(1)
        else:
            self.stacked.setCurrentIndex(0)

    def _setup_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(28, 28, 28, 28)
        outer_layout.setSpacing(16)

        # 1. Header Branding
        brand_layout = QVBoxLayout()
        brand_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_layout.setSpacing(4)

        logo_label = QLabel("🛒 SMART GROCERY")
        logo_label.setStyleSheet("font-size: 22px; font-weight: 800; color: #0D9488; letter-spacing: 0.5px;")
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub_logo = QLabel("Offline Retail Store Management & POS")
        sub_logo.setStyleSheet("font-size: 12px; color: #64748B; font-weight: 500;")
        sub_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        brand_layout.addWidget(logo_label)
        brand_layout.addWidget(sub_logo)
        outer_layout.addLayout(brand_layout)

        # 2. Stacked Widget (Page 0: Login, Page 1: Initial Setup)
        self.stacked = QStackedWidget(self)

        # ---- PAGE 0: LOGIN ----
        login_widget = QWidget()
        login_layout = QVBoxLayout(login_widget)
        login_layout.setContentsMargins(0, 10, 0, 0)
        login_layout.setSpacing(12)

        login_title = QLabel("Store Owner Login")
        login_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0F172A;")
        login_layout.addWidget(login_title)

        login_desc = QLabel("Enter your local store credentials to sign in.")
        login_desc.setStyleSheet("font-size: 12px; color: #64748B;")
        login_layout.addWidget(login_desc)

        login_layout.addSpacing(4)

        login_layout.addWidget(QLabel("Username"))
        self.login_user_input = QLineEdit()
        self.login_user_input.setPlaceholderText("Enter username (e.g. admin)")
        self.login_user_input.setText("admin")
        self.login_user_input.returnPressed.connect(self._on_login)
        login_layout.addWidget(self.login_user_input)

        login_layout.addWidget(QLabel("Password"))
        pass_row = QHBoxLayout()
        self.login_pass_input = QLineEdit()
        self.login_pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_pass_input.setPlaceholderText("Enter password")
        self.login_pass_input.returnPressed.connect(self._on_login)
        pass_row.addWidget(self.login_pass_input)

        self.toggle_pass_btn = QPushButton("👁")
        self.toggle_pass_btn.setFixedSize(32, 34)
        self.toggle_pass_btn.setToolTip("Show / Hide password")
        self.toggle_pass_btn.clicked.connect(self._toggle_login_password_visibility)
        pass_row.addWidget(self.toggle_pass_btn)
        login_layout.addLayout(pass_row)

        self.login_error_label = QLabel("")
        self.login_error_label.setStyleSheet("color: #DC2626; font-size: 12px; font-weight: 600;")
        self.login_error_label.setWordWrap(True)
        login_layout.addWidget(self.login_error_label)

        self.login_btn = QPushButton("🔓  Log In")
        self.login_btn.setProperty("class", "primary-btn")
        self.login_btn.setFixedHeight(38)
        self.login_btn.clicked.connect(self._on_login)
        login_layout.addWidget(self.login_btn)

        # Switch to Register Link
        switch_row = QHBoxLayout()
        switch_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.switch_to_reg_btn = QPushButton("New computer setup? Register Owner Account")
        self.switch_to_reg_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #0D9488;
                font-size: 11px;
                font-weight: 600;
                text-decoration: underline;
                padding: 4px;
            }
            QPushButton:hover {
                color: #0F766E;
            }
        """)
        self.switch_to_reg_btn.clicked.connect(lambda: self.stacked.setCurrentIndex(1))
        switch_row.addWidget(self.switch_to_reg_btn)
        login_layout.addLayout(switch_row)

        self.stacked.addWidget(login_widget)

        # ---- PAGE 1: FIRST-TIME REGISTRATION ----
        reg_widget = QWidget()
        reg_layout = QVBoxLayout(reg_widget)
        reg_layout.setContentsMargins(0, 10, 0, 0)
        reg_layout.setSpacing(10)

        reg_title = QLabel("Initial Store Account Setup")
        reg_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0F172A;")
        reg_layout.addWidget(reg_title)

        reg_desc = QLabel("Set up your local offline store owner account.")
        reg_desc.setStyleSheet("font-size: 12px; color: #64748B;")
        reg_layout.addWidget(reg_desc)

        reg_layout.addWidget(QLabel("Store / Trading Name"))
        self.reg_store_input = QLineEdit()
        self.reg_store_input.setPlaceholderText("e.g. Smart Grocery Supermarket")
        self.reg_store_input.setText("Smart Grocery Store")
        reg_layout.addWidget(self.reg_store_input)

        reg_layout.addWidget(QLabel("Owner Full Name *"))
        self.reg_fullname_input = QLineEdit()
        self.reg_fullname_input.setPlaceholderText("e.g. Ramesh Kumar")
        reg_layout.addWidget(self.reg_fullname_input)

        reg_layout.addWidget(QLabel("Login Username *"))
        self.reg_username_input = QLineEdit()
        self.reg_username_input.setPlaceholderText("Choose username (e.g. admin)")
        self.reg_username_input.setText("admin")
        reg_layout.addWidget(self.reg_username_input)

        reg_layout.addWidget(QLabel("Password (Min 6 chars) *"))
        self.reg_pass_input = QLineEdit()
        self.reg_pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.reg_pass_input.setPlaceholderText("Create secure password")
        reg_layout.addWidget(self.reg_pass_input)

        reg_layout.addWidget(QLabel("Confirm Password *"))
        self.reg_confirm_input = QLineEdit()
        self.reg_confirm_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.reg_confirm_input.setPlaceholderText("Re-type password")
        self.reg_confirm_input.returnPressed.connect(self._on_register)
        reg_layout.addWidget(self.reg_confirm_input)

        self.reg_error_label = QLabel("")
        self.reg_error_label.setStyleSheet("color: #DC2626; font-size: 12px; font-weight: 600;")
        self.reg_error_label.setWordWrap(True)
        reg_layout.addWidget(self.reg_error_label)

        self.register_btn = QPushButton("✔  Create Account & Continue")
        self.register_btn.setProperty("class", "primary-btn")
        self.register_btn.setFixedHeight(38)
        self.register_btn.clicked.connect(self._on_register)
        reg_layout.addWidget(self.register_btn)

        # Back to Login Link
        back_row = QHBoxLayout()
        back_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.switch_to_login_btn = QPushButton("Already have credentials? Back to Login")
        self.switch_to_login_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #64748B;
                font-size: 11px;
                font-weight: 600;
                padding: 4px;
            }
            QPushButton:hover {
                color: #0F172A;
            }
        """)
        self.switch_to_login_btn.clicked.connect(lambda: self.stacked.setCurrentIndex(0))
        back_row.addWidget(self.switch_to_login_btn)
        reg_layout.addLayout(back_row)

        self.stacked.addWidget(reg_widget)

        outer_layout.addWidget(self.stacked)

    def _toggle_login_password_visibility(self) -> None:
        """Toggle between password masking and plaintext viewing."""
        if self.login_pass_input.echoMode() == QLineEdit.EchoMode.Password:
            self.login_pass_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_pass_btn.setText("🔒")
        else:
            self.login_pass_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_pass_btn.setText("👁")

    def _on_login(self) -> None:
        """Verify user credentials locally using PBKDF2 hash comparison."""
        username = self.login_user_input.text().strip()
        password = self.login_pass_input.text()

        if not username or not password:
            self.login_error_label.setText("Please enter both username and password.")
            return

        user = self.settings_service.authenticate_user(username, password)
        if user:
            self.authenticated_user = user
            self.login_error_label.setText("")
            self.accept()
        else:
            self.login_error_label.setText("Invalid username or password. Please verify and try again.")
            self.login_pass_input.selectAll()
            self.login_pass_input.setFocus()

    def _on_register(self) -> None:
        """Process first-time store registration and persist credentials."""
        store_name = self.reg_store_input.text().strip()
        fullname = self.reg_fullname_input.text().strip()
        username = self.reg_username_input.text().strip()
        password = self.reg_pass_input.text()
        confirm = self.reg_confirm_input.text()

        success, msg = self.settings_service.register_owner_account(
            username=username,
            password=password,
            confirm_password=confirm,
            full_name=fullname,
            store_name=store_name,
        )

        if not success:
            self.reg_error_label.setText(msg)
            return

        # Auto-authenticate newly registered user
        user = self.settings_service.authenticate_user(username, password)
        if user:
            self.authenticated_user = user
            self.accept()
        else:
            self.stacked.setCurrentIndex(0)
            self.login_user_input.setText(username)
            self.login_pass_input.setFocus()
