# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for Smart Grocery Desktop Application.

Bundles Python 3.14, PySide6 6.12, SQLite 3, ReportLab, Pandas, Matplotlib,
Scikit-learn, and assets into an optimized, self-contained Windows executable.
"""

from pathlib import Path
import sys

block_cipher = None
project_root = Path.cwd()

added_files = [
    (str(project_root / "assets"), "assets"),
]

hidden_imports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtPrintSupport",
    "reportlab",
    "reportlab.platypus",
    "reportlab.lib",
    "reportlab.lib.colors",
    "reportlab.lib.pagesizes",
    "reportlab.lib.styles",
    "reportlab.lib.units",
    "PIL",
    "PIL.Image",
    "PIL.ImageDraw",
    "pandas",
    "numpy",
    "matplotlib",
    "matplotlib.backends.backend_qtagg",
    "matplotlib.figure",
    "matplotlib.ticker",
    "sklearn",
    "sklearn.linear_model",
    "scipy",
    "sqlite3",
    "unittest",
    "pyparsing",
]

a = Analysis(
    ["main.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=added_files,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SmartGrocery",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "assets" / "app_icon.ico") if (project_root / "assets" / "app_icon.ico").exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SmartGrocery",
)
