# Smart Grocery — Developer & Customization Guide

This guide is designed for developers and store owners who want to inspect, organize, customize, and extend **Smart Grocery** before or after freezing an executable release.

---

## 1. Core Development Philosophy

### Interpreted Source Execution vs. Compiling to `.exe`
- **Smart Grocery runs directly from Python source code**.
- Any modification made to Python source files (`.py`) or stylesheets (`ui/styles.py`) takes effect **immediately** upon running the application. There is **no compilation step needed** during development or customization!
- **When to build an executable?**
  Only compile to `dist\SmartGrocery\SmartGrocery.exe` (using `build_exe.bat` or `python build_app.py`) when you are completely satisfied with your changes and want to distribute a standalone package to users who do not have Python installed.
- **Can you make changes afterwards?**
  **Yes, absolutely.** You can modify any source file at any time, run tests, and re-compile the `.exe` with a single command whenever you wish.

---

## 2. Quick Command Reference

| Action | Quick Command / Script | Description |
| :--- | :--- | :--- |
| **Launch Application** | Double-click `run.bat` or `python main.py` | Starts the desktop application directly from source. |
| **Run All 75 Tests** | Double-click `run_tests.bat` or `python -m unittest discover -s tests -p "test_*.py" -v` | Verifies database, billing, inventory, AI, and UI tests. |
| **Populate Demo Data** | `python seed_demo_data.py --days 14` | Generates 15 realistic products and 14 days of sales history. |
| **Reset & Re-seed Data** | `python seed_demo_data.py --clear --days 14` | Clears products & sales, then seeds fresh demo data. |
| **Build Executable** | Double-click `build_exe.bat` or `python build_app.py` | Bundles into standalone Windows binary in `dist\SmartGrocery\`. |

---

## 3. Architecture & File Directory Map

```
Smart_Grocery/
│
├── run.bat                     # 1-click Windows launcher (runs from source)
├── run_tests.bat               # 1-click automated test runner (75 tests)
├── build_exe.bat               # 1-click executable packager
├── seed_demo_data.py           # Sample product & 14-day sales history generator
├── main.py                     # App bootstrap, Qt event loop & high-DPI scaling
├── build_app.py                # Build automation pipeline (tests -> PyInstaller -> Inno Setup)
├── smart_grocery.spec          # PyInstaller bundle specification
│
├── ui/                         # Presentation Layer (PySide6 / Qt)
│   ├── styles.py               # Modern Retail QSS design system (Colors, fonts, cards)
│   ├── main_window.py          # Top header, responsive sidebar & 8 stacked pages
│   ├── pos_view.py             # POS billing, quick barcode entry, tender selection
│   ├── products_view.py        # Catalog grid, category dialog & product CRUD dialog
│   ├── inventory_view.py       # Stock ledger, low-stock warnings, inward receipt dialog
│   ├── sales_view.py           # Historical sales ledger & invoice preview dialog
│   ├── reports_view.py         # Business intelligence, 5 charts & CSV/PDF export
│   ├── ai_view.py              # Replenishment advisor, lead-time slider, offline chatbot
│   └── settings_view.py        # Store profile, database backups & security
│
├── modules/                    # Business Logic Layer (Pure Python)
│   ├── billing_service.py      # Cart calculations, exact Decimal math & atomic checkout
│   ├── product_service.py      # Catalog CRUD, barcode uniqueness & soft deactivation
│   ├── inventory_service.py    # Stock movements journal & physical adjustments
│   └── settings_service.py     # Store configuration & PBKDF2 password updates
│
├── ai/                         # Machine Learning & Demand Forecasting Layer
│   ├── forecasting_service.py  # Moving averages, trend velocity, safety stock & ROP
│   └── assistant_service.py    # 100% offline conversational natural-language shop assistant
│
├── reports/                    # Reporting, PDF Invoices & Spooler Printing
│   ├── analytics_service.py    # Turnover aggregations, hourly curves, CSV & PDF exports
│   ├── sales_service.py        # Sales ledger queries & unalterable line-item snapshots
│   ├── invoice_generator.py    # ReportLab 80mm thermal receipt & A4 tax invoice builder
│   └── printer_service.py      # Qt print dialog spooler & default PDF viewer launcher
│
├── barcode/                    # Hardware Barcode & Label Generation
│   ├── scanner_handler.py      # USB HID hardware event filter (<60ms keystroke burst)
│   └── label_generator.py      # EAN-13 check digit math & pure-Python SVG barcode renderer
│
├── database/                   # Data Access & Resilience Layer (SQLite)
│   ├── connection.py           # DatabaseManager, WAL mode & foreign-key enforcement
│   ├── schema.py               # 7 relational tables, check constraints & 9 indexes
│   ├── repository.py           # Dashboard aggregates & settings accessors
│   ├── backup_service.py       # Online atomic backups & disaster recovery restore
│   ├── security.py             # Salted PBKDF2-HMAC-SHA256 password hashing
│   └── seed.py                 # Default admin, 11 categories & initial settings
│
└── tests/                      # Automated Test Suite (75 Tests Passing)
```

---

## 4. Customization Recipes

### Recipe 1: Changing Brand Colors & Visual Theme
All visual styling is centralized in [ui/styles.py](file:///c:/Users/MY%20PC/Downloads/Smart_Grocery/ui/styles.py).

To adjust the primary brand color, open `ui/styles.py` and modify the color palette variables at the top of the file:
```python
# ui/styles.py

# Primary Teal / Emerald Brand Palette
COLOR_PRIMARY = "#0D9488"        # Change to "#2563EB" for Blue, "#7C3AED" for Purple, "#059669" for Emerald
COLOR_PRIMARY_HOVER = "#0F766E"  # Slightly darker hover state
COLOR_PRIMARY_LIGHT = "#CCFBF1"  # Light tint for active tabs and selection highlights

# Dark Sidebar Palette
COLOR_SIDEBAR_BG = "#0F172A"     # Slate-900 background for navigation bar
COLOR_SIDEBAR_TEXT = "#94A3B8"   # Muted silver for unselected icons
COLOR_SIDEBAR_ACTIVE = "#1E293B" # Dark card background for active menu item
```
Save the file and run `run.bat`—your new color scheme takes effect immediately across all screens!

---

### Recipe 2: Changing Store Details, Currency & Default Tax
You can change store settings in two ways:

1. **Inside the Running App (No Code Needed)**:
   - Navigate to the **Settings** page in the left sidebar.
   - Edit the **Store Name**, **Address**, **Phone**, **Tax Identification (GSTIN)**, **Currency Symbol** (e.g. `₹`, `$`, `€`, `£`), and **Default Tax Rate %**.
   - Click **Save Store Profile**. Settings are saved instantly to SQLite.

2. **In Code for Default Initial Installations**:
   - Open [database/seed.py](file:///c:/Users/MY%20PC/Downloads/Smart_Grocery/database/seed.py#L24-L35).
   - Edit `DEFAULT_SETTINGS` dictionary entries:
     ```python
     DEFAULT_SETTINGS = [
         ("store_name", "Your Supermarket Name", "Trading shop name"),
         ("currency_symbol", "$", "Display currency symbol"),
         ("tax_rate_percent", "5.0", "Default standard tax rate"),
         ...
     ]
     ```

---

### Recipe 3: Customizing Invoice & Thermal Receipt Layouts
Receipt and invoice formatting is handled in [reports/invoice_generator.py](file:///c:/Users/MY%20PC/Downloads/Smart_Grocery/reports/invoice_generator.py).

- **80mm Thermal Receipt**: See `build_thermal_receipt_pdf()`.
  - The page width is set to `80 * mm` (`226.77` points).
  - To add a custom header or return policy, edit the `Paragraph` blocks under the receipt header or footer.
- **A4 Formal Tax Invoice**: See `build_a4_tax_invoice_pdf()`.
  - Formatted using standard ReportLab `Table` and `Paragraph` elements with full company header, customer details, itemized lines, subtotal, discount, tax, and total.

---

### Recipe 4: Tuning the AI Demand Forecasting Parameters
The mathematical replenishment engine lives in [ai/forecasting_service.py](file:///c:/Users/MY%20PC/Downloads/Smart_Grocery/ai/forecasting_service.py).

Key formulas you can adjust:
- **Service Level Safety Factor ($Z$)**:
  - By default, $Z = 1.65$ provides a 95% service level cycle.
  - To target a 99% service level (ideal for critical staples), adjust $Z = 2.33$:
    ```python
    # In ai/forecasting_service.py -> calculate_product_forecast()
    z_score = 1.65  # Change to 2.33 for 99% service level
    ```
- **Default Supplier Lead Time ($L$)**:
  - Configurable directly from the UI slider in the **AI Forecasting** tab (1 to 30 days, default: 7 days).
- **Stockout Risk Classification**:
  - `OUT_OF_STOCK`: Current stock is 0.
  - `CRITICAL`: Stock covers less than 3 days of average consumption.
  - `REORDER_NOW`: Current stock $\le$ Reorder Point ($ROP = ADC \times L + SS$).
  - `OPTIMAL`: Healthy buffer (cover between $L$ and 60 days).
  - `OVERSTOCKED`: Current inventory covers more than 60 days of demand.

---

### Recipe 5: Extending the Offline AI Shop Assistant
The natural-language shop assistant in [ai/assistant_service.py](file:///c:/Users/MY%20PC/Downloads/Smart_Grocery/ai/assistant_service.py) operates 100% offline without any internet connection or external API keys.

To add new conversational questions or keywords:
1. Open `ai/assistant_service.py`.
2. In `answer_query(self, user_query: str)`, add new intent branches:
   ```python
   if any(w in query_clean for w in ["best margin", "highest profit", "most profitable"]):
       return self._answer_highest_profit_products()
   ```
3. Implement the query handler method using `self.db_manager` to query the SQLite database.

---

## 5. Data Storage & Database Management

### Local Data Directory
Smart Grocery strictly stores all user data in the standard Windows Local AppData directory:
```
%LOCALAPPDATA%\SmartGrocery\
│
├── smart_grocery.db            # Primary SQLite database (WAL mode)
├── backups\                    # Compressed / timestamped database backups
└── invoices\                   # Generated PDF receipts and tax invoices
```

### Complete Database Reset
If you want to start completely fresh with an empty database:
1. Close the application.
2. In Windows Explorer or PowerShell, delete `%LOCALAPPDATA%\SmartGrocery\smart_grocery.db`.
3. Launch `run.bat`. The application will recreate fresh tables and default settings automatically.
4. (Optional) Run `python seed_demo_data.py` to re-populate sample products.

---

## 6. Automated Testing & Verification

Smart Grocery comes with **75 comprehensive automated unit and integration tests** covering every layer:

```bash
# Run the entire test suite
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v

# Or simply double-click:
run_tests.bat
```

To run tests for a specific module:
```bash
# Billing and checkout tests
.\.venv\Scripts\python.exe -m unittest tests/test_billing.py

# AI forecasting and assistant tests
.\.venv\Scripts\python.exe -m unittest tests/test_ai_forecasting.py

# Barcode scanner tests
.\.venv\Scripts\python.exe -m unittest tests/test_barcode.py

# Settings, backup and disaster recovery tests
.\.venv\Scripts\python.exe -m unittest tests/test_settings_and_backup.py
```

---

## 7. Packaging & Final Distribution

When all your customizations and tests are complete:

```bash
# Double-click build_exe.bat or run:
.\.venv\Scripts\python.exe build_app.py
```

This automated pipeline:
1. Runs the entire 75-test suite to verify no regressions exist.
2. Invokes PyInstaller with `smart_grocery.spec`.
3. Compiles the standalone executable into `dist\SmartGrocery\SmartGrocery.exe`.
4. (Optional) Compiles the Windows installer `dist_installer\SmartGrocery_v1.0.0_Windows_Setup.exe` if Inno Setup 6 is installed.
