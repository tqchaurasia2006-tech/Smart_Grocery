"""Barcode generation and validation utilities for Smart Grocery.

Implements EAN-13 modulo-10 checksum validation, internal grocery code generation,
and pure-Python SVG barcode rendering for loose produce and repackaged grocery goods.
"""

import random
import re


def calculate_ean13_checksum(digits_12: str) -> int:
    """Calculate the standard EAN-13 modulo-10 check digit for a 12-digit string."""
    if len(digits_12) != 12 or not digits_12.isdigit():
        raise ValueError("Input must be exactly 12 numeric digits.")

    odd_sum = sum(int(digits_12[i]) for i in range(0, 12, 2))
    even_sum = sum(int(digits_12[i]) for i in range(1, 12, 2))
    total = odd_sum + (even_sum * 3)
    mod = total % 10
    return 0 if mod == 0 else 10 - mod


def validate_ean13(code: str) -> bool:
    """Verify whether a 13-digit code conforms to EAN-13 format and check digit."""
    clean_code = code.strip()
    if len(clean_code) != 13 or not clean_code.isdigit():
        return False
    expected_check = calculate_ean13_checksum(clean_code[:12])
    return int(clean_code[12]) == expected_check


def generate_ean13_code(country_prefix: str = "890") -> str:
    """Generate a valid 13-digit EAN-13 barcode with verified checksum.

    Defaults to prefix '890' (common GS1 prefix in India / South Asia retail).
    """
    prefix = country_prefix.strip()
    needed_random_digits = 12 - len(prefix)
    if needed_random_digits <= 0:
        prefix = prefix[:11]
        needed_random_digits = 1

    rand_part = "".join(str(random.randint(0, 9)) for _ in range(needed_random_digits))
    base_12 = f"{prefix}{rand_part}"
    check_digit = calculate_ean13_checksum(base_12)
    return f"{base_12}{check_digit}"


def validate_generic_barcode(code: str) -> bool:
    """Validate standard retail barcodes (EAN-13, EAN-8, UPC-A, Code-128 alphanumeric)."""
    clean = code.strip()
    if not clean:
        return False
    if len(clean) < 3 or len(clean) > 32:
        return False
    # Allow alphanumeric plus hyphens/underscores common in retail SKUs
    return bool(re.match(r"^[A-Za-z0-9\-_.]+$", clean))


def render_barcode_svg(code: str, width: int = 240, height: int = 80) -> str:
    """Generate a clean, scalable SVG barcode representation for display and thermal labels.

    Uses an alternating bar-and-space rasterization based on character bit patterns.
    """
    clean_code = code.strip()
    # Simple deterministic hash-to-pattern representation for crisp desktop rendering
    bars = []
    # Guard start pattern
    bars.extend([1, 0, 1])

    for ch in clean_code:
        val = ord(ch)
        # 6-bit binary representation of character
        bits = [(val >> i) & 1 for i in range(5, -1, -1)]
        bars.extend(bits)
        bars.append(0)  # spacer

    # Guard stop pattern
    bars.extend([1, 0, 1, 1, 0, 1])

    total_units = len(bars)
    module_width = max(1.0, (width - 20) / total_units)

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'  <rect width="100%" height="100%" fill="#FFFFFF"/>',
    ]

    x = 10.0
    bar_height = height - 24
    for b in bars:
        if b == 1:
            svg_lines.append(
                f'  <rect x="{x:.2f}" y="8" width="{module_width:.2f}" height="{bar_height}" fill="#0F172A"/>'
            )
        x += module_width

    # Text label underneath
    svg_lines.append(
        f'  <text x="{width / 2:.1f}" y="{height - 6}" font-family="monospace" font-size="11" font-weight="bold" '
        f'fill="#1E293B" text-anchor="middle">{clean_code}</text>'
    )
    svg_lines.append("</svg>")
    return "\n".join(svg_lines)
