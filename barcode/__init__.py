"""Barcode hardware integration layer for Smart Grocery.

Supports USB HID / keyboard emulation barcode scanner input,
code lookup, validation, and optional label generation.
"""

from barcode.label_generator import (
    calculate_ean13_checksum,
    generate_ean13_code,
    render_barcode_svg,
    validate_ean13,
    validate_generic_barcode,
)
from barcode.scanner_handler import BarcodeScannerListener

__all__ = [
    "BarcodeScannerListener",
    "calculate_ean13_checksum",
    "validate_ean13",
    "generate_ean13_code",
    "validate_generic_barcode",
    "render_barcode_svg",
]
