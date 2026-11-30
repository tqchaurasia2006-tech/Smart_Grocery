# Smart Grocery

**Smart Grocery** is a professional, offline-first grocery shop management and point-of-sale (POS) desktop application built with Python 3.14 and PySide6 (Qt 6.12).

---

## Key Features

- **Offline-First Architecture**: Core product lookup, billing, and inventory management function completely offline.
- **Modern Desktop Interface**: Clean, professional desktop interface designed for fast retail workflows.
- **Modular Design**: Strict separation between Presentation (`ui/`), Business Logic (`modules/`), and Data Access (`database/`).
- **Precision Accounting**: All currency calculations use exact `Decimal` arithmetic.
- **Inventory Auditing**: Real-time stock movement tracking and low-stock alerts.
- **Hardware Integration**: USB barcode scanner support in keyboard/HID mode.
- **Printable Invoices**: PDF and receipt printing with unalterable historical snapshots.
- **AI-Powered Forecasting**: Predictive inventory replenishment recommendations based on empirical sales velocity.

---

## Technical Stack

- **Language**: Python 3.14.7 (Active in `.venv`)
- **UI Framework**: PySide6 6.12.0 (Qt 6.12)
- **Database Engine**: Local SQLite 3 with strict foreign keys & WAL mode
- **Data Analytics**: Pandas 3.1.1 & NumPy 2.5.5
- **Machine Learning**: Scikit-learn 1.9.1 & SciPy 1.18.1
- **Data Visualization**: Matplotlib 3.11.2 (Embedded Qt Canvas)
- **PDF Generation**: ReportLab 5.1.0 & Pillow 13.0.0
- **Packaging & Setup**: PyInstaller 6.22.3 & Inno Setup 6
- **Release Version**: v1.0.0 (Windows 64-bit Desktop Release)
- **Target OS**: Windows 10 & Windows 11 (64-bit)

---

## Release v1.0.0 Assets

The official first production release has been compiled and verified:

| Release Artifact | Path | Description |
|:---|:---|:---|
| **Standalone Executable** | `dist/SmartGrocery/SmartGrocery.exe` | Zero-dependency standalone Windows executable ready to run immediately. |
| **Portable ZIP Archive** | `dist/SmartGrocery_v1.0.0_Portable_x64.zip` | Complete 64-bit portable application bundle (121 MB) for instant deployment. |
| **Installer Script** | `installer/smart_grocery_setup.iss` | Inno Setup 6 script to compile `SmartGrocery_v1.0.0_Windows_Setup.exe`. |
| **User Data Location** | `%LOCALAPPDATA%\SmartGrocery\smart_grocery.db` | Independent user database directory preserving data across upgrades. |

### Default Credentials
- **Username**: `admin`
- **Password**: `admin123` *(Can be updated securely in the Settings tab via PBKDF2-HMAC-SHA256)*

---

## Project Structure

```
Smart_Grocery/
│
├── main.py                     # Application entry point & Qt initialization
├── build_app.py                # Automated test runner and PyInstaller/Inno build pipeline
├── smart_grocery.spec          # PyInstaller bundle specification
├── requirements.txt            # Python production dependencies
├── README.md                   # Comprehensive project documentation
├── PROJECT_CONTEXT.md          # Architectural context & engineering invariants
├── .gitignore                  # Git ignore rules
│
├── database/                   # SQLite engine, connection, schema & backup service
│   ├── connection.py           # DB connection manager, pragmas & WAL mode
│   ├── schema.py               # Table schema definitions & foreign keys
│   ├── repository.py           # Repository queries & dashboard stats
│   ├── backup_service.py       # Online atomic backups & disaster recovery
│   ├── security.py             # PBKDF2-HMAC-SHA256 password hashing
│   └── seed.py                 # Initial categories, settings & admin account
│
├── modules/                    # Core business logic services
│   ├── product_service.py      # Product catalog, barcode uniqueness & soft deletion
│   ├── inventory_service.py    # Stock movement journal & adjustments
│   ├── billing_service.py      # Cart calculations & atomic POS transactions
│   └── settings_service.py     # Store configuration & admin credentials
│
├── ai/                         # Machine learning & forecasting layer
│   ├── forecasting_service.py  # Moving averages, trend regression, safety stock & ROP
│   └── assistant_service.py    # 100% offline natural language shop assistant
│
├── barcode/                    # Hardware barcode scanner & label generator
│   ├── scanner_handler.py      # USB HID hardware event filter & keystroke burst detector
│   └── label_generator.py      # EAN-13 check digit math & pure-Python SVG generator
│
├── reports/                    # Sales reports, invoice generator & printer support
│   ├── analytics_service.py    # Sales aggregations, COGS, CSV & PDF exports
│   ├── sales_service.py        # Historical sales ledger & item snapshots
│   ├── invoice_generator.py    # ReportLab 80mm thermal & A4 invoice builder
│   └── printer_service.py      # Physical printer spooler & PDF viewer launcher
│
├── ui/                         # PySide6 desktop views, components & design system
│   ├── main_window.py          # Primary application window & stacked navigation
│   ├── products_view.py        # Product catalog & category management dialogs
│   ├── inventory_view.py       # Stock overview, inward receipt & adjustment dialogs
│   ├── pos_view.py             # Point of Sale billing, cart & checkout success
│   ├── sales_view.py           # Sales ledger & invoice preview dialog
│   ├── reports_view.py         # Business intelligence, charts & export toolbar
│   ├── ai_view.py              # Replenishment advisor & offline chat assistant
│   ├── settings_view.py        # Store profile, database backups & security
│   └── styles.py               # Unified application stylesheet (QSS)
│
├── installer/                  # Inno Setup Windows installer script
│   └── smart_grocery_setup.iss # Production Windows installer configuration
│
├── assets/                     # Application icons and branding assets
│   ├── app_icon.png            # Application high-resolution logo
│   └── app_icon.ico            # Multi-resolution Windows executable icon
│
└── tests/                      # Automated test suite (89 tests passing)
    ├── test_database.py        # SQLite foreign keys, transactions & schema
    ├── test_products.py        # Product CRUD, barcodes & soft deactivation
    ├── test_inventory.py       # Stock in, adjustments & movement journal
    ├── test_billing.py         # Cart math, discounts & atomic checkout
    ├── test_barcode.py         # EAN-13 math & USB HID scanner handler
    ├── test_invoices.py        # ReportLab thermal & A4 invoice generation
    ├── test_analytics.py       # Sales BI, daily trends, CSV & PDF reports
    ├── test_ai_forecasting.py  # Trend regression, safety stock & offline NLP
    ├── test_settings_and_backup.py # Store settings, PBKDF2 & disaster recovery
    ├── test_expiry.py          # Perishable product tracking, date boundaries & alerts
    ├── test_screen_fit.py      # Window adaptability (1366x768 / 1080p) & POS layout
    └── test_ui_launch.py       # Full UI navigation & cross-view integration
```

---

## Getting Started

### Prerequisites

- Windows 10 or Windows 11 (64-bit)
- Python 3.14.7 installed in virtual environment `.venv`

### Quick Launchers (1-Click on Windows)

- **Launch Application**: Double-click `run.bat`
- **Run All 89 Tests**: Double-click `run_tests.bat`
- **Populate Realistic Demo Data**: `python seed_demo_data.py --days 14`
- **Build Executable (When Ready)**: Double-click `build_exe.bat`
- **Customization Guide**: See [CUSTOMIZATION_GUIDE.md](CUSTOMIZATION_GUIDE.md) for how to customize themes, taxes, receipts, and AI forecasting.

### Running the Application

Launch directly using the virtual environment:

```powershell
.\.venv\Scripts\python.exe main.py
```

### Running Automated Test Suite (89 Tests)

To execute the complete automated test suite across all 10 milestones:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Or run the build verifier:

```powershell
.\.venv\Scripts\python.exe build_app.py --test-only
```

### Building the Standalone Windows Executable & Installer

To build the self-contained executable bundle (`dist/SmartGrocery/SmartGrocery.exe`):

```powershell
.\.venv\Scripts\python.exe build_app.py
```

To compile the Windows Setup Installer (`SmartGrocery_v1.0.0_Windows_Setup.exe`):
1. Install [Inno Setup 6](https://jrsoftware.org/isinfo.php).
2. Open and compile `installer/smart_grocery_setup.iss`.

---

## Development Milestones Roadmap

All 10 project milestones are complete and verified:

- [x] **Milestone 1**: Project Skeleton & Responsive Desktop Shell
- [x] **Milestone 2**: Local SQLite Engine, Schema & Foreign Key Constraints
- [x] **Milestone 3**: Category & Product Catalog Management (CRUD & Soft Deactivation)
- [x] **Milestone 4**: Inventory Movement Auditing & Stock Adjustments
- [x] **Milestone 5**: Point of Sale (POS) Billing Engine & Decimal Math
- [x] **Milestone 6**: Hardware Barcode Scanner Integration & EAN-13 Label Generator
- [x] **Milestone 7**: Invoice PDF Generation (80mm Thermal & A4) & Spooler Printing
- [x] **Milestone 8**: Sales History & Analytical Reports (Turnover, Trends, CSV/PDF)
- [x] **Milestone 9**: AI Demand Forecasting & Replenishment Advisor (Scikit-Learn Trends & Assistant)
- [x] **Milestone 10**: Settings, Database Backup & Recovery, and Windows Packaging
