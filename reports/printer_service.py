"""Printing dispatch and PDF document viewing utilities for Smart Grocery.

Interfaces with Windows printer spooler and QtPrintSupport for physical receipt
and document printing, and system PDF viewers for digital inspection.
"""

import os
from pathlib import Path
import subprocess

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QMessageBox, QWidget


def open_pdf_in_system_viewer(file_path: str | Path) -> bool:
    """Open a generated invoice PDF in the native Windows PDF viewer or web browser."""
    path = Path(file_path)
    if not path.exists():
        return False

    try:
        # Native Windows shell open
        os.startfile(str(path))
        return True
    except AttributeError:
        # Cross-platform Qt fallback
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
    except Exception:
        return False


def prompt_print_dialog(parent: QWidget | None = None) -> bool:
    """Prompt the native Windows printer selection dialog using QtPrintSupport."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    dialog = QPrintDialog(printer, parent)

    if dialog.exec() == QPrintDialog.DialogCode.Accepted:
        # Printer selected and confirmed
        return True
    return False
