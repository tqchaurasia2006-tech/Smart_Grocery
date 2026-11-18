"""Unit tests for Smart Grocery Barcode Scanner Integration and Label Generation.

Verifies EAN-13 modulo-10 checksum validation, automatic barcode generation,
SVG rendering, and USB HID scanner keystroke burst interception.
"""

import os
from pathlib import Path
import sys
import time
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QWidget

from barcode.label_generator import (
    calculate_ean13_checksum,
    generate_ean13_code,
    render_barcode_svg,
    validate_ean13,
    validate_generic_barcode,
)
from barcode.scanner_handler import BarcodeScannerListener


class TestBarcodeModule(unittest.TestCase):
    """Test suite for barcode checksums, generation, and scanner listener."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    # -------------------------------------------------------------------------
    # EAN-13 Validation & Generation Tests
    # -------------------------------------------------------------------------

    def test_ean13_checksum_calculation(self) -> None:
        """Verify standard GS1 EAN-13 modulo-10 check digit math."""
        # 890123456789 -> check digit 0
        check1 = calculate_ean13_checksum("890123456789")
        self.assertEqual(check1, 0)
        self.assertTrue(validate_ean13("8901234567890"))

        # 400638133393 -> check digit 1 (Stabilo Boss highlighter)
        check2 = calculate_ean13_checksum("400638133393")
        self.assertEqual(check2, 1)
        self.assertTrue(validate_ean13("4006381333931"))

        # Corrupted check digit must fail
        self.assertFalse(validate_ean13("4006381333939"))

    def test_generate_ean13_code(self) -> None:
        """Verify generated EAN-13 code has 13 digits and valid checksum."""
        code = generate_ean13_code(country_prefix="890")
        self.assertEqual(len(code), 13)
        self.assertTrue(code.startswith("890"))
        self.assertTrue(code.isdigit())
        self.assertTrue(validate_ean13(code))

    def test_validate_generic_barcode(self) -> None:
        """Verify generic retail barcode validation."""
        self.assertTrue(validate_generic_barcode("8901234567890"))
        self.assertTrue(validate_generic_barcode("SKU-ORGANIC-01"))
        self.assertFalse(validate_generic_barcode(""))
        self.assertFalse(validate_generic_barcode("A" * 50))  # Exceeds max length

    def test_render_barcode_svg(self) -> None:
        """Verify SVG barcode string generation."""
        svg = render_barcode_svg("8901234567890", width=200, height=70)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)
        self.assertIn("8901234567890", svg)

    # -------------------------------------------------------------------------
    # USB HID Scanner Event Filter Tests
    # -------------------------------------------------------------------------

    def test_scanner_listener_simulate_scan(self) -> None:
        """Verify simulate_scan emits barcode_scanned signal."""
        listener = BarcodeScannerListener()
        scanned_results = []
        listener.barcode_scanned.connect(lambda code: scanned_results.append(code))

        listener.simulate_scan("8905555444333")
        self.assertEqual(len(scanned_results), 1)
        self.assertEqual(scanned_results[0], "8905555444333")

    def test_scanner_listener_rapid_burst_interception(self) -> None:
        """Verify rapid keystroke burst ending with Enter triggers barcode_scanned."""
        listener = BarcodeScannerListener(max_interval_ms=100, min_barcode_length=4)
        scanned_results = []
        listener.barcode_scanned.connect(lambda code: scanned_results.append(code))

        widget = QWidget()
        code_to_send = "890123"

        # Dispatch keystrokes in rapid succession (< 10ms apart)
        for char in code_to_send:
            ev = QKeyEvent(QEvent.Type.KeyPress, ord(char), Qt.KeyboardModifier.NoModifier, char)
            consumed = listener.eventFilter(widget, ev)
            self.assertFalse(consumed)  # Characters pass through

        # Terminator (Enter)
        term_ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r")
        consumed_term = listener.eventFilter(widget, term_ev)
        self.assertTrue(consumed_term)  # Terminator is consumed by scanner filter

        # Verify decoded barcode
        self.assertEqual(len(scanned_results), 1)
        self.assertEqual(scanned_results[0], "890123")

    def test_scanner_listener_slow_keystrokes_reset(self) -> None:
        """Verify slow human typing (> max_interval_ms) resets buffer and avoids false scans."""
        listener = BarcodeScannerListener(max_interval_ms=30, min_barcode_length=4)
        scanned_results = []
        listener.barcode_scanned.connect(lambda code: scanned_results.append(code))

        widget = QWidget()

        # Send first char
        ev1 = QKeyEvent(QEvent.Type.KeyPress, ord("8"), Qt.KeyboardModifier.NoModifier, "8")
        listener.eventFilter(widget, ev1)

        # Wait longer than max_interval_ms to simulate human pause
        time.sleep(0.05)

        # Send second char
        ev2 = QKeyEvent(QEvent.Type.KeyPress, ord("9"), Qt.KeyboardModifier.NoModifier, "9")
        listener.eventFilter(widget, ev2)

        # Terminator
        term_ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r")
        consumed = listener.eventFilter(widget, term_ev)

        # Buffer was reset, length < min_length (4), so no scan emitted
        self.assertFalse(consumed)
        self.assertEqual(len(scanned_results), 0)


if __name__ == "__main__":
    unittest.main()
