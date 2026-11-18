"""USB HID Barcode Scanner hardware listener and event filter for Smart Grocery.

Captures rapid keystroke bursts sent by handheld USB barcode scanners,
distinguishes automated hardware input from manual cashier typing,
and routes detected barcodes directly to point-of-sale checkout.
"""

import time
from typing import Callable

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QWidget


class BarcodeScannerListener(QObject):
    """Global Qt event filter that listens for rapid barcode scanner bursts."""

    # Signal emitted when a clean, completed barcode is decoded from the scanner
    barcode_scanned = Signal(str)

    # Signal emitted on scanner status update (e.g. hardware ready, scan detected)
    status_updated = Signal(str)

    def __init__(
        self,
        max_interval_ms: int = 60,
        min_barcode_length: int = 3,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.max_interval_ms = max_interval_ms
        self.min_barcode_length = min_barcode_length

        self._buffer: list[str] = []
        self._last_key_time: float = 0.0
        self._is_enabled: bool = True

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable global scanner event interception."""
        self._is_enabled = enabled
        if not enabled:
            self._reset_buffer()

    def _reset_buffer(self) -> None:
        self._buffer.clear()
        self._last_key_time = 0.0

    def simulate_scan(self, barcode: str) -> None:
        """Simulate a physical barcode scan event for diagnostics and automated testing."""
        clean_code = barcode.strip()
        if clean_code:
            self.status_updated.emit(f"Scan simulated: {clean_code}")
            self.barcode_scanned.emit(clean_code)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Intercept low-level Qt key events across the application."""
        if not self._is_enabled or event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(watched, event)

        key_event: QKeyEvent = event  # type: ignore
        current_time = time.time()
        elapsed_ms = (current_time - self._last_key_time) * 1000.0 if self._last_key_time > 0 else 0.0

        key = key_event.key()
        text = key_event.text()

        # Check for terminator key (Enter / Return / Tab)
        is_terminator = key in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Tab,
        )

        if is_terminator:
            # If buffer has collected enough characters in a rapid burst
            if len(self._buffer) >= self.min_barcode_length:
                scanned_barcode = "".join(self._buffer).strip()
                self._reset_buffer()
                if scanned_barcode:
                    self.status_updated.emit(f"Barcode decoded: {scanned_barcode}")
                    self.barcode_scanned.emit(scanned_barcode)
                    # Consume the terminator event so it doesn't trigger dialogs or buttons
                    return True

            self._reset_buffer()
            return super().eventFilter(watched, event)

        # Ignore non-printable keys (Shift, Ctrl, Alt, F-keys)
        if not text or len(text) != 1 or not text.isprintable():
            return super().eventFilter(watched, event)

        # If too much time has passed since the last character, this is slow manual typing
        if self._buffer and elapsed_ms > self.max_interval_ms:
            # Reset buffer to start fresh from this character
            self._buffer = [text]
        else:
            self._buffer.append(text)

        self._last_key_time = current_time

        # Allow the key event to proceed to the focused widget
        return super().eventFilter(watched, event)
