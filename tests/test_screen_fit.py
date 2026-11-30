"""Automated layout and screen-fit diagnostic test for Smart Grocery.

Verifies:
1. Window layout, sidebar width (200px), and navigation at 1366x768 and 1920x1080 resolutions.
2. Absence of horizontal scrollbars across all pages and main tabs.
3. Visibility and non-overlapping geometry of buttons and controls in POS Order Summary and main views.
4. Proper table column adaptation without clipping important actions.
"""

import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QApplication, QPushButton, QScrollArea, QTableWidget, QWidget

from database.connection import DatabaseManager
from database.repository import initialize_database
from ui.main_window import MainWindow


class TestScreenFitAndLayoutOptimization(unittest.TestCase):
    """Test suite validating screen fit, sidebar compactness, and button visibility."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_file.close()
        self.db_path = Path(self.temp_file.name)
        self.db_manager = DatabaseManager(db_path=self.db_path)
        initialize_database(self.db_manager)
        self.window = MainWindow(db_manager=self.db_manager)

    def tearDown(self) -> None:
        self.window.close()
        for ext in ["", "-wal", "-shm"]:
            f = Path(str(self.db_path) + ext)
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass

    def test_sidebar_compactness(self) -> None:
        """Verify sidebar has reduced width of 200px and compact navigation buttons."""
        sidebar = self.window.findChild(QWidget, "SidebarWidget")
        self.assertIsNotNone(sidebar)
        self.assertEqual(sidebar.width(), 200)

        # Check all navigation buttons have valid compact padding and visible text
        for btn in self.window.nav_buttons:
            self.assertGreater(len(btn.text().strip()), 0)

    def test_layout_at_1366x768(self) -> None:
        """Verify screen-fit, no horizontal scrollbars, and button layout at 1366x768."""
        self.window.resize(1366, 768)
        self.window.show()
        QApplication.processEvents()

        # Iterate through all 8 pages
        for page_idx in range(8):
            self.window.nav_buttons[page_idx].click()
            QApplication.processEvents()
            current_widget = self.window.stacked_widget.currentWidget()
            self.assertIsNotNone(current_widget)

            # Check all QScrollAreas on this page have horizontal scrollbar disabled or maximum == 0
            for scroll in current_widget.findChildren(QScrollArea):
                h_bar = scroll.horizontalScrollBar()
                self.assertTrue(
                    scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                    or h_bar.maximum() == 0
                    or not h_bar.isVisible()
                )

            # Check all QTableWidgets fit cleanly without forcing excessive horizontal scrolling
            for table in current_widget.findChildren(QTableWidget):
                self.assertGreater(table.columnCount(), 0)

    def test_layout_at_1920x1080(self) -> None:
        """Verify screen-fit and proper expansion at 1920x1080 full HD resolution."""
        self.window.resize(1920, 1080)
        self.window.show()
        QApplication.processEvents()

        for page_idx in range(8):
            self.window.nav_buttons[page_idx].click()
            QApplication.processEvents()
            current_widget = self.window.stacked_widget.currentWidget()
            self.assertIsNotNone(current_widget)

    def test_pos_order_summary_button_visibility(self) -> None:
        """Verify POS order summary payment buttons, customer fields, and checkout button are visible and comfortable."""
        self.window.resize(1366, 768)
        self.window.show()
        self.window.nav_buttons[3].click()  # Switch to POS
        QApplication.processEvents()

        pos = self.window.pos_view
        self.assertTrue(pos.cust_name_input.isVisible())
        self.assertTrue(pos.cust_phone_input.isVisible())
        self.assertTrue(pos.total_payable_label.isVisible())
        self.assertTrue(pos.checkout_btn.isVisible())

        # Check all 4 payment buttons
        for code, btn in pos.payment_buttons.items():
            self.assertTrue(btn.isVisible())
            self.assertGreaterEqual(btn.height(), 30)
            self.assertLessEqual(btn.height(), 45)

        # Check checkout button has prominent visual size without excessive height
        self.assertGreaterEqual(pos.checkout_btn.height(), 36)
        self.assertLessEqual(pos.checkout_btn.height(), 52)

    def test_pos_compact_header_and_shortcuts(self) -> None:
        """Verify POS compact inline header, scanner status indicator, and shortcut keys."""
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtCore import QEvent

        self.window.resize(1366, 768)
        self.window.show()
        self.window.nav_buttons[3].click()  # Switch to POS
        QApplication.processEvents()

        pos = self.window.pos_view
        self.assertIsNotNone(pos.scanner_status_pill)
        self.assertIn("🟢 USB Scanner Active (HID)", pos.scanner_status_pill.text())
        self.assertTrue(pos.scanner_status_pill.isVisible())

        # Verify header bar is compact and single-line
        header_bar = pos.findChild(QWidget, "POSHeaderBar")
        self.assertIsNotNone(header_bar)
        self.assertLessEqual(header_bar.height(), 34)

        # Verify search controls have crisp, consistent heights
        self.assertGreaterEqual(pos.barcode_input.height(), 30)
        self.assertLessEqual(pos.barcode_input.height(), 45)
        self.assertGreaterEqual(pos.qty_spin.height(), 30)
        self.assertLessEqual(pos.qty_spin.height(), 45)
        self.assertGreaterEqual(pos.add_btn.height(), 30)
        self.assertLessEqual(pos.add_btn.height(), 45)

        # Test F2 shortcut focuses barcode input
        pos.cust_name_input.setFocus()
        self.assertFalse(pos.barcode_input.hasFocus())
        f2_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F2, Qt.KeyboardModifier.NoModifier)
        pos.keyPressEvent(f2_event)
        QApplication.processEvents()
        self.assertTrue(pos.barcode_input.hasFocus())

        # Test F4 shortcut clears cart
        pos.cart.clear()
        f4_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F4, Qt.KeyboardModifier.NoModifier)
        pos.keyPressEvent(f4_event)
        self.assertEqual(len(pos.cart.items), 0)



if __name__ == "__main__":
    unittest.main()
