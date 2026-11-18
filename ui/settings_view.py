"""Application Settings, Database Backups, and Disaster Recovery UI for Smart Grocery.

Provides store profile configuration, tax rules, currency symbols, hardware scanner settings,
PBKDF2 security credential updates, atomic online SQLite backups, and safe verification recovery.
"""

from decimal import Decimal
import os
from pathlib import Path
import sys
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.backup_service import DatabaseBackupService
from database.connection import DatabaseManager
from modules.settings_service import SettingsService, StoreProfile


class SettingsView(QWidget):
    """Primary Settings, Hardware Configuration, and Database Disaster Recovery view."""

    # Emitted when store metadata changes (updates invoice headers / status bars)
    settings_changed = Signal()
    # Emitted when a database restore completes (reloads all views across the application)
    database_restored = Signal()

    def __init__(self, db_manager: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_manager = db_manager
        self.settings_service = SettingsService(self.db_manager)
        self.backup_service = DatabaseBackupService(self.db_manager)

        self._setup_ui()
        self.refresh_settings_view()

    def _setup_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        self.main_layout = QVBoxLayout(container)
        self.main_layout.setContentsMargins(20, 16, 20, 16)
        self.main_layout.setSpacing(12)

        # 1. Header
        self._build_header(self.main_layout)

        # 2. Main Tabs
        self._build_tabs(self.main_layout)

        scroll_area.setWidget(container)
        outer_layout.addWidget(scroll_area)

    def _build_header(self, layout: QVBoxLayout) -> None:
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Application Settings & Disaster Recovery")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Configure store profile, tax rules, hardware peripherals, administrator security, and automated database backups.")
        subtitle.setObjectName("HeaderSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        layout.addLayout(title_col)

    def _build_tabs(self, layout: QVBoxLayout) -> None:
        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(560)

        # Tab 1: Store Profile
        self.store_tab = QWidget()
        self._build_store_tab(self.store_tab)
        self.tabs.addTab(self.store_tab, "🏬  Store Profile & Invoicing")

        # Tab 2: Backup & Restore
        self.backup_tab = QWidget()
        self._build_backup_tab(self.backup_tab)
        self.tabs.addTab(self.backup_tab, "📦  Database Backup & Recovery")

        # Tab 3: Security & Credentials
        self.security_tab = QWidget()
        self._build_security_tab(self.security_tab)
        self.tabs.addTab(self.security_tab, "🔒  Security & Admin Profile")

        # Tab 4: System Diagnostics
        self.system_tab = QWidget()
        self._build_system_tab(self.system_tab)
        self.tabs.addTab(self.system_tab, "ℹ️  System & Software Info")

        layout.addWidget(self.tabs)

    # ----------------------------------------------------------------------
    # Tab 1: Store Profile & Invoicing Settings
    # ----------------------------------------------------------------------
    def _build_store_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(20, 20, 20, 20)
        tab_layout.setSpacing(16)

        form_frame = QFrame()
        form_frame.setProperty("class", "section-card")
        grid = QGridLayout(form_frame)
        grid.setContentsMargins(20, 20, 20, 20)
        grid.setSpacing(14)

        # Store Name
        grid.addWidget(QLabel("Store Trading Name *"), 0, 0)
        self.store_name_input = QLineEdit()
        self.store_name_input.setPlaceholderText("e.g. Smart Grocery Mart")
        grid.addWidget(self.store_name_input, 0, 1)

        # Store Address
        grid.addWidget(QLabel("Store Address"), 1, 0)
        self.store_address_input = QLineEdit()
        self.store_address_input.setPlaceholderText("Street address, City, Postal Code")
        grid.addWidget(self.store_address_input, 1, 1)

        # Contact Phone
        grid.addWidget(QLabel("Store Contact Phone"), 2, 0)
        self.store_phone_input = QLineEdit()
        self.store_phone_input.setPlaceholderText("+91 98765 43210")
        grid.addWidget(self.store_phone_input, 2, 1)

        # GSTIN / Tax ID
        grid.addWidget(QLabel("GSTIN / Tax Identification"), 3, 0)
        self.store_gstin_input = QLineEdit()
        self.store_gstin_input.setPlaceholderText("Optional GSTIN / VAT Registration #")
        grid.addWidget(self.store_gstin_input, 3, 1)

        # Currency Symbol
        grid.addWidget(QLabel("Currency Symbol *"), 4, 0)
        self.currency_input = QLineEdit()
        self.currency_input.setPlaceholderText("₹")
        self.currency_input.setFixedWidth(100)
        grid.addWidget(self.currency_input, 4, 1)

        # Tax Rate %
        grid.addWidget(QLabel("Default Tax Rate (%) *"), 5, 0)
        self.tax_rate_spin = QDoubleSpinBox()
        self.tax_rate_spin.setRange(0.0, 100.0)
        self.tax_rate_spin.setDecimals(2)
        self.tax_rate_spin.setSuffix(" %")
        self.tax_rate_spin.setFixedWidth(120)
        grid.addWidget(self.tax_rate_spin, 5, 1)

        # Barcode Scanner Suffix
        grid.addWidget(QLabel("Barcode Scanner Terminator *"), 6, 0)
        self.scanner_suffix_combo = QComboBox()
        self.scanner_suffix_combo.addItems(["ENTER", "TAB", "NONE"])
        self.scanner_suffix_combo.setFixedWidth(120)
        grid.addWidget(self.scanner_suffix_combo, 6, 1)

        # Low Stock Alert Threshold
        grid.addWidget(QLabel("Default Low Stock Alert Threshold *"), 7, 0)
        self.low_stock_spin = QDoubleSpinBox()
        self.low_stock_spin.setRange(0.1, 9999.0)
        self.low_stock_spin.setDecimals(1)
        self.low_stock_spin.setSuffix(" units")
        self.low_stock_spin.setFixedWidth(120)
        grid.addWidget(self.low_stock_spin, 7, 1)

        # Invoice Footer Message
        grid.addWidget(QLabel("Invoice Footer Message"), 8, 0)
        self.invoice_footer_input = QLineEdit()
        self.invoice_footer_input.setPlaceholderText("Thank you for shopping with us! Please visit again.")
        grid.addWidget(self.invoice_footer_input, 8, 1)

        tab_layout.addWidget(form_frame)

        # Save Button
        btn_row = QHBoxLayout()
        self.save_store_btn = QPushButton("💾  Save Store Settings")
        self.save_store_btn.setProperty("class", "primary-btn")
        self.save_store_btn.clicked.connect(self._on_save_store_profile)
        btn_row.addWidget(self.save_store_btn)
        btn_row.addStretch()
        tab_layout.addLayout(btn_row)
        tab_layout.addStretch()

    # ----------------------------------------------------------------------
    # Tab 2: Database Backup & Recovery
    # ----------------------------------------------------------------------
    def _build_backup_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(20, 20, 20, 20)
        tab_layout.setSpacing(14)

        # Active Database Info Card
        info_frame = QFrame()
        info_frame.setStyleSheet("background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; padding: 14px;")
        i_layout = QHBoxLayout(info_frame)
        i_layout.setSpacing(20)

        self.db_path_label = QLabel(f"<b>Active Database:</b> {self.db_manager.db_path}")
        self.db_path_label.setStyleSheet("color: #0F172A; font-size: 12px;")
        self.db_size_label = QLabel("<b>Size:</b> —")
        self.db_size_label.setStyleSheet("color: #0D9488; font-size: 12px;")

        i_layout.addWidget(self.db_path_label, 1)
        i_layout.addWidget(self.db_size_label)
        tab_layout.addWidget(info_frame)

        # Backup Action Toolbar
        action_bar = QHBoxLayout()
        action_bar.setSpacing(10)

        self.create_backup_btn = QPushButton("📦  Create Instant Backup")
        self.create_backup_btn.setProperty("class", "primary-btn")
        self.create_backup_btn.clicked.connect(self._on_create_backup)
        action_bar.addWidget(self.create_backup_btn)

        self.open_folder_btn = QPushButton("📁  Open Backups Folder")
        self.open_folder_btn.setProperty("class", "secondary-btn")
        self.open_folder_btn.clicked.connect(self._on_open_backup_folder)
        action_bar.addWidget(self.open_folder_btn)

        self.browse_restore_btn = QPushButton("📂  Restore From External File...")
        self.browse_restore_btn.setProperty("class", "secondary-btn")
        self.browse_restore_btn.clicked.connect(self._on_browse_and_restore)
        action_bar.addWidget(self.browse_restore_btn)

        action_bar.addStretch()
        tab_layout.addLayout(action_bar)

        # Backups Table
        table_lbl = QLabel("Existing Database Backup Archives")
        table_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #0F172A; margin-top: 6px;")
        tab_layout.addWidget(table_lbl)

        self.backup_table = QTableWidget()
        self.backup_table.setColumnCount(5)
        self.backup_table.setHorizontalHeaderLabels([
            "Backup Archive Filename",
            "Size",
            "Timestamp Created",
            "Integrity Status",
            "Disaster Recovery Action",
        ])
        self.backup_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.backup_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.backup_table.setColumnWidth(1, 80)
        self.backup_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.backup_table.setColumnWidth(2, 140)
        self.backup_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.backup_table.setColumnWidth(3, 90)
        self.backup_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.backup_table.setColumnWidth(4, 155)
        self.backup_table.verticalHeader().setVisible(False)
        self.backup_table.setAlternatingRowColors(True)
        tab_layout.addWidget(self.backup_table)

    # ----------------------------------------------------------------------
    # Tab 3: Security & Administrator Profile
    # ----------------------------------------------------------------------
    def _build_security_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(20, 20, 20, 20)
        tab_layout.setSpacing(16)

        sec_frame = QFrame()
        sec_frame.setProperty("class", "section-card")
        grid = QGridLayout(sec_frame)
        grid.setContentsMargins(20, 20, 20, 20)
        grid.setSpacing(14)

        # Account Info
        grid.addWidget(QLabel("Administrator Username"), 0, 0)
        self.admin_user_lbl = QLabel("admin")
        self.admin_user_lbl.setStyleSheet("font-weight: 700; color: #0F172A;")
        grid.addWidget(self.admin_user_lbl, 0, 1)

        grid.addWidget(QLabel("Full Name"), 1, 0)
        self.admin_name_input = QLineEdit()
        self.admin_name_input.setPlaceholderText("Store Owner / Administrator")
        grid.addWidget(self.admin_name_input, 1, 1)

        # Current Password
        grid.addWidget(QLabel("Current Password *"), 2, 0)
        self.curr_pwd_input = QLineEdit()
        self.curr_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.curr_pwd_input.setPlaceholderText("Enter existing password")
        grid.addWidget(self.curr_pwd_input, 2, 1)

        # New Password
        grid.addWidget(QLabel("New Password * (Min 6 chars)"), 3, 0)
        self.new_pwd_input = QLineEdit()
        self.new_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_pwd_input.setPlaceholderText("Enter new secure password")
        grid.addWidget(self.new_pwd_input, 3, 1)

        # Confirm New Password
        grid.addWidget(QLabel("Confirm New Password *"), 4, 0)
        self.confirm_pwd_input = QLineEdit()
        self.confirm_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_pwd_input.setPlaceholderText("Re-type new password")
        grid.addWidget(self.confirm_pwd_input, 4, 1)

        tab_layout.addWidget(sec_frame)

        # Security Protocol Callout
        sec_notice = QLabel(
            "🔒 <b>Security Protocol:</b> Passwords are never stored in plain text. Smart Grocery uses "
            "salted PBKDF2-HMAC-SHA256 with 100,000 iterations to protect against rainbow-table and offline dictionary attacks."
        )
        sec_notice.setStyleSheet("background: #EFF6FF; border: 1px solid #BFDBFE; color: #1E40AF; border-radius: 6px; padding: 10px 14px; font-size: 11px;")
        sec_notice.setWordWrap(True)
        tab_layout.addWidget(sec_notice)

        btn_row = QHBoxLayout()
        self.update_pwd_btn = QPushButton("🔑  Update Administrator Password")
        self.update_pwd_btn.setProperty("class", "primary-btn")
        self.update_pwd_btn.clicked.connect(self._on_update_admin_password)
        btn_row.addWidget(self.update_pwd_btn)
        btn_row.addStretch()
        tab_layout.addLayout(btn_row)
        tab_layout.addStretch()

    # ----------------------------------------------------------------------
    # Tab 4: System Information
    # ----------------------------------------------------------------------
    def _build_system_tab(self, tab: QWidget) -> None:
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(20, 20, 20, 20)
        tab_layout.setSpacing(16)

        sys_frame = QFrame()
        sys_frame.setProperty("class", "section-card")
        grid = QGridLayout(sys_frame)
        grid.setContentsMargins(20, 20, 20, 20)
        grid.setSpacing(12)

        import PySide6
        import sqlite3
        import reportlab
        import pandas
        import matplotlib
        import sklearn

        info_items = [
            ("Application Version", "Smart Grocery v1.0.0 (Production Windows Release)"),
            ("Operating System", f"Microsoft Windows ({os.name})"),
            ("Python Runtime", f"Python {sys.version.split()[0]} (64-bit)"),
            ("Graphical User Interface", f"PySide6 {PySide6.__version__} (Qt {PySide6.QtCore.__version__})"),
            ("Database Engine", f"SQLite 3 ({sqlite3.sqlite_version}) — WAL Journal & Foreign Keys ON"),
            ("Invoice PDF Generator", f"ReportLab {reportlab.__version__}"),
            ("Data Analytics Engine", f"Pandas {pandas.__version__} & NumPy"),
            ("Data Visualization", f"Matplotlib {matplotlib.__version__}"),
            ("Machine Learning / Forecasting", f"Scikit-learn {sklearn.__version__}"),
            ("Network Mode", "🟢 100% Offline-First (No external cloud dependencies)"),
        ]

        for row, (k, v) in enumerate(info_items):
            lbl_k = QLabel(f"<b>{k}:</b>")
            lbl_k.setStyleSheet("color: #475569; font-size: 12px;")
            lbl_v = QLabel(v)
            lbl_v.setStyleSheet("color: #0F172A; font-size: 12px;")
            grid.addWidget(lbl_k, row, 0)
            grid.addWidget(lbl_v, row, 1)

        tab_layout.addWidget(sys_frame)
        tab_layout.addStretch()

    # ----------------------------------------------------------------------
    # Controller Operations
    # ----------------------------------------------------------------------
    def refresh_settings_view(self) -> None:
        """Reload all configuration inputs from SQLite."""
        # 1. Store Profile
        profile = self.settings_service.get_store_profile()
        self.store_name_input.setText(profile.store_name)
        self.store_address_input.setText(profile.store_address)
        self.store_phone_input.setText(profile.store_phone)
        self.store_gstin_input.setText(profile.store_gstin)
        self.currency_input.setText(profile.currency_symbol)
        self.tax_rate_spin.setValue(float(profile.tax_rate_percent))
        idx = self.scanner_suffix_combo.findText(profile.scanner_suffix)
        if idx >= 0:
            self.scanner_suffix_combo.setCurrentIndex(idx)
        self.low_stock_spin.setValue(float(profile.low_stock_threshold))
        self.invoice_footer_input.setText(profile.invoice_footer)

        # 2. Admin User
        admin = self.settings_service.get_admin_user()
        if admin:
            self.admin_user_lbl.setText(admin["username"])
            self.admin_name_input.setText(admin["full_name"])

        # 3. Database Info & Backups
        db_path = self.db_manager.db_path
        if isinstance(db_path, Path) and db_path.exists():
            sz_kb = db_path.stat().st_size / 1024
            sz_str = f"{sz_kb:.1f} KB" if sz_kb < 1024 else f"{sz_kb / 1024:.2f} MB"
            self.db_path_label.setText(f"<b>Active Database:</b> {db_path}")
            self.db_size_label.setText(f"<b>Size:</b> {sz_str}")
        else:
            self.db_path_label.setText(f"<b>Active Database:</b> {db_path}")
            self.db_size_label.setText("<b>Size:</b> In-Memory / Clean")

        self._refresh_backups_table()

    def _refresh_backups_table(self) -> None:
        backups = self.backup_service.list_backups()
        self.backup_table.setRowCount(len(backups))

        for row, b in enumerate(backups):
            # Filename
            prefix = "🛡️ " if b["is_safety_snapshot"] else "📦 "
            self.backup_table.setItem(row, 0, QTableWidgetItem(f"{prefix}{b['filename']}"))

            # Size
            self.backup_table.setItem(row, 1, QTableWidgetItem(b["size_formatted"]))

            # Created Time
            self.backup_table.setItem(row, 2, QTableWidgetItem(b["created_at"]))

            # Integrity Status
            status_item = QTableWidgetItem("Verified OK" if b["is_valid"] else "Corrupt")
            status_item.setForeground(Qt.GlobalColor.darkGreen if b["is_valid"] else Qt.GlobalColor.red)
            self.backup_table.setItem(row, 3, status_item)

            # Restore Action Button
            restore_btn = QPushButton("🔄  Restore This")
            restore_btn.setProperty("class", "secondary-btn")
            restore_btn.setStyleSheet("padding: 3px 8px; font-size: 11px;")
            restore_btn.setEnabled(b["is_valid"])
            restore_btn.clicked.connect(lambda _, p=b["path"]: self._confirm_and_restore(p))
            self.backup_table.setCellWidget(row, 4, restore_btn)

    def _on_save_store_profile(self, show_dialog: bool = True) -> None:
        try:
            profile = StoreProfile(
                store_name=self.store_name_input.text().strip(),
                store_address=self.store_address_input.text().strip(),
                store_phone=self.store_phone_input.text().strip(),
                store_gstin=self.store_gstin_input.text().strip(),
                currency_symbol=self.currency_input.text().strip() or "₹",
                tax_rate_percent=Decimal(str(round(self.tax_rate_spin.value(), 2))),
                scanner_suffix=self.scanner_suffix_combo.currentText(),
                low_stock_threshold=Decimal(str(round(self.low_stock_spin.value(), 1))),
                invoice_footer=self.invoice_footer_input.text().strip(),
            )
            self.settings_service.update_store_profile(profile)
            if show_dialog:
                QMessageBox.information(self, "Settings Saved", "Store profile settings updated successfully.")
            self.settings_changed.emit()
        except Exception as exc:
            if show_dialog:
                QMessageBox.critical(self, "Validation Error", f"Failed to save settings:\n{exc}")
            else:
                raise

    def _on_update_admin_password(self, show_dialog: bool = True) -> None:
        old_pwd = self.curr_pwd_input.text()
        new_pwd = self.new_pwd_input.text()
        confirm_pwd = self.confirm_pwd_input.text()
        full_name = self.admin_name_input.text().strip()

        ok, msg = self.settings_service.change_admin_password(
            old_password=old_pwd,
            new_password=new_pwd,
            confirm_password=confirm_pwd,
            full_name=full_name,
        )

        if ok:
            if show_dialog:
                QMessageBox.information(self, "Security Updated", msg)
            self.curr_pwd_input.clear()
            self.new_pwd_input.clear()
            self.confirm_pwd_input.clear()
        else:
            if show_dialog:
                QMessageBox.warning(self, "Password Update Failed", msg)

    def _on_create_backup(self, show_dialog: bool = True) -> None:
        try:
            backup_path = self.backup_service.create_backup()
            if show_dialog:
                QMessageBox.information(
                    self,
                    "Backup Completed",
                    f"Atomic database backup successfully created!\n\nLocation:\n{backup_path}",
                )
            self._refresh_backups_table()
        except Exception as exc:
            if show_dialog:
                QMessageBox.critical(self, "Backup Error", f"Failed to create backup:\n{exc}")
            else:
                raise

    def _on_open_backup_folder(self) -> None:
        import subprocess
        backups_dir = self.backup_service.backups_dir
        if backups_dir.exists():
            subprocess.Popen(["explorer", str(backups_dir)])
        else:
            QMessageBox.information(self, "Directory", f"Backup directory: {backups_dir}")

    def _on_browse_and_restore(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select SQLite Database Backup to Restore",
            str(self.backup_service.backups_dir),
            "SQLite Database (*.db *.sqlite *.bak)",
        )
        if file_path:
            self._confirm_and_restore(Path(file_path))

    def _confirm_and_restore(self, backup_file: Path) -> None:
        reply = QMessageBox.warning(
            self,
            "Confirm Database Restoration",
            f"⚠️ ATTENTION: Restoring from this backup will overwrite the current live database!\n\n"
            f"Archive: {backup_file.name}\n\n"
            f"An automatic pre-restore safety snapshot will be created before proceeding.\n\n"
            f"Are you sure you want to proceed?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        ok, msg = self.backup_service.restore_backup(backup_file)
        if ok:
            QMessageBox.information(
                self,
                "Database Restored",
                f"Database restored successfully!\n\nAll application views will now reload from the restored database.",
            )
            self.refresh_settings_view()
            self.database_restored.emit()
        else:
            QMessageBox.critical(self, "Restoration Failed", f"Failed to restore database:\n{msg}")
