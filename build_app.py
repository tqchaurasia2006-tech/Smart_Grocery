"""Automated packaging and build pipeline for Smart Grocery Windows Desktop Release.

Executes full test suite verification, bundles the application into a standalone
executable using PyInstaller, and prepares the Inno Setup Windows installer.
"""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import unittest


def run_test_suite() -> bool:
    """Execute all automated unit and integration tests before initiating packaging."""
    print("=" * 70)
    print("STEP 1: Executing Full Automated Test Suite Verification")
    print("=" * 70)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir="tests", pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=1)
    result = runner.run(suite)

    if not result.wasSuccessful():
        print("\n[ERROR] Test suite failed! Halting build pipeline to prevent shipping broken software.")
        return False

    print("\n[SUCCESS] All automated tests passed cleanly!\n")
    return True


def build_pyinstaller_bundle() -> bool:
    """Invoke PyInstaller to generate the standalone Windows desktop bundle."""
    print("=" * 70)
    print("STEP 2: Building Standalone Windows Executable via PyInstaller")
    print("=" * 70)

    spec_file = Path("smart_grocery.spec")
    if not spec_file.exists():
        print(f"[ERROR] Specification file not found: {spec_file}")
        return False

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        str(spec_file),
    ]

    print(f"Executing: {' '.join(cmd)}\n")
    proc = subprocess.run(cmd)

    if proc.returncode != 0:
        print(f"\n[ERROR] PyInstaller compilation failed with code {proc.returncode}.")
        return False

    exe_path = Path("dist") / "SmartGrocery" / "SmartGrocery.exe"
    if not exe_path.exists():
        print(f"[ERROR] Expected binary not found: {exe_path}")
        return False

    print(f"\n[SUCCESS] Standalone executable compiled successfully at: {exe_path.resolve()}\n")
    return True


def build_inno_setup_installer() -> bool:
    """Check for Inno Setup compiler (ISCC) and compile Windows installer if present."""
    print("=" * 70)
    print("STEP 3: Checking Inno Setup Compiler (ISCC.exe)")
    print("=" * 70)

    iss_file = Path("installer") / "smart_grocery_setup.iss"
    if not iss_file.exists():
        print(f"[ERROR] Installer script not found: {iss_file}")
        return False

    # Look for iscc.exe in common installation directories
    iscc_candidates = [
        shutil.which("iscc"),
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe"),
    ]

    iscc_path = None
    for cand in iscc_candidates:
        if cand and Path(cand).exists():
            iscc_path = Path(cand)
            break

    if not iscc_path:
        print("[INFO] Inno Setup compiler (ISCC.exe) is not installed in standard paths.")
        print(f"[INFO] To build the setup installer, install Inno Setup 6 and compile: {iss_file.resolve()}")
        print("[INFO] The standalone application in dist/SmartGrocery is ready to run directly.")
        return True

    print(f"Found Inno Setup Compiler at: {iscc_path}")
    cmd = [str(iscc_path), str(iss_file.resolve())]
    proc = subprocess.run(cmd)

    if proc.returncode == 0:
        print("\n[SUCCESS] Windows Setup Installer generated successfully in dist_installer/\n")
        return True
    else:
        print(f"\n[WARNING] Inno Setup compilation exited with code {proc.returncode}.")
        return False


def main() -> int:
    """Run full build pipeline."""
    if not run_test_suite():
        return 1

    # Optional CLI flag: pass --test-only to stop after test suite
    if "--test-only" in sys.argv:
        print("[INFO] --test-only flag provided. Halting after tests.")
        return 0

    if not build_pyinstaller_bundle():
        return 1

    build_inno_setup_installer()
    print("=" * 70)
    print("🎉 Smart Grocery Build Pipeline Completed Successfully!")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
