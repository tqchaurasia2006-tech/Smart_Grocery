# SMART GROCERY — PROJECT ARCHITECTURE & CONTEXT

## 1. Executive Summary
**Smart Grocery** is a professional, installable Windows desktop application designed for single-computer, offline-first grocery retail management. It unifies product cataloging, inventory auditing, barcode-driven point-of-sale (POS) billing, invoice generation, sales analytics, and intelligent stock demand forecasting.

## 2. Target Platforms & Environment
- **Operating Systems**: Windows 10 (64-bit), Windows 11 (64-bit)
- **Runtime**: Python 3.14.7 (Active in `.venv`)
- **GUI Framework**: PySide6 6.12.0 (Qt 6.12.0 for Python)
- **Database**: Local SQLite 3 with strict foreign key constraints enabled per connection
- **Execution Model**: Single-computer, offline-first (zero external cloud dependencies for core retail operations)

## 3. Layered Architectural Principles
To ensure maintainability, testability, and stability across long-term development:
1. **Presentation Layer (`ui/`)**: Pure PySide6 UI views, components, layouts, and styles. Never contains raw SQL queries or direct database connections.
2. **Business / Service Layer (`modules/`)**: Orchestrates business rules, cart calculations, stock deduction limits, and operational permissions (e.g., `ProductService`, `InventoryService`, `BillingService`).
3. **Data Access Layer (`database/`)**: Repository pattern managing connection lifecycle, atomic SQLite transactions, and prepared parameterized SQL statements.
4. **Hardware Integration (`barcode/`)**: Dedicated input filtering and event handlers for USB HID barcode scanners.
5. **Reporting & Invoicing (`reports/`)**: ReportLab document builder for PDF generation and Qt PrintSupport for physical receipt/A4 printing.
6. **Intelligence Layer (`ai/`)**: Statistical demand estimation, low-stock reorder recommendations, and constrained rule-based store assistant.

## 4. Fundamental Engineering Invariants
- **Monetary Precision**: All currency calculations must use `Decimal` or integer minor units (paise). Floating-point arithmetic for billing totals is strictly forbidden.
- **Atomic Operations**: Billing completion and stock inventory deductions must execute within a single atomic SQLite transaction (`BEGIN IMMEDIATE ... COMMIT`). If any sub-operation fails, the entire transaction rolls back.
- **Historical Immutability**: Historical sales records and line items store snapshot unit prices at the time of sale. Changes to product selling prices never retroactively mutate past sales records.
- **Soft Deletion**: Products referenced in historical sales records must never be hard-deleted from the database; they are deactivated (`is_active = 0`).
- **Writable User Data Directory**: The production SQLite database, backups, and logs are stored in the user application data directory (`%LOCALAPPDATA%\SmartGrocery\`), never inside the read-only program files installation folder.
- **Security**: Passwords must be hashed (never stored in plaintext). User roles control sensitive managerial actions.
- **AI Decision Safety**: AI demand forecasting suggestions require explicit shop-owner approval before any stock or order adjustments are enacted.

## 5. Development Milestones Roadmap
- [x] **Milestone 1**: Initial Project Skeleton & Responsive Desktop Shell (PySide6 MainWindow, Navigation, Dashboard Preview)
- [x] **Milestone 2**: SQLite Database Engine, Schema Definition, Foreign Keys & Migration Manager
- [x] **Milestone 3**: Category & Product Catalog Management (CRUD, Barcode Validation, Soft Deactivation)
- [x] **Milestone 4**: Inventory & Stock Movement Auditing (Stock In, Adjustments, Min-Stock Threshold Alerts)
- [x] **Milestone 5**: Point of Sale (POS) Billing Engine (Cart Management, Decimal Calculations, Payment Modes)
- [x] **Milestone 6**: Hardware Barcode Scanner Integration (USB HID Event Filtering & Quick Lookup)
- [x] **Milestone 7**: Invoice Generation & Printing Engine (ReportLab PDF Generation & Thermal/A4 Printing)
- [x] **Milestone 8**: Sales History & Analytical Reports (Turnover Summaries, Daily Trends, Category Distribution, Peak Hours, CSV & ReportLab PDF Exports)
- [x] **Milestone 9**: AI Demand Forecasting & Replenishment Advisor (Moving Averages, Scikit-Learn Trends, Safety Stock, Offline Assistant)
- [x] **Milestone 10**: Application Settings, Automated Backups, Packaging, Inno Setup Windows Installer & System Verification

## 6. Milestone 8 Implementation Summary — Business Intelligence & Reports
- **Analytics Service Layer (`reports/analytics_service.py`)**:
  - `TurnoverSummary`: Real-time aggregation of gross subtotal, discounts applied, taxes collected, net revenue, total orders, units sold, Cost of Goods Sold (COGS), gross profit, and gross profit margin percentage.
  - `DailyTrendPoint`: Continuous date interval analysis with zero-filled non-trading days for clean time-series visualization.
  - `CategoryPerformance`: Revenue breakdown, order frequency, units sold, and percentage share per retail category.
  - `ProductSalesPerformance`: Product ranking by gross turnover or units sold with profit margin calculation.
  - `HourlyTrafficPoint`: 24-hour retail customer traffic and turnover distribution identifying store rush hours.
  - `PaymentBreakdown`: Tender volume and percentage share across cash, UPI, card, and split payment modes.
  - `export_sales_ledger_csv`: Itemized invoice audit report exported via Pandas to CSV.
  - `export_summary_pdf`: Executive A4 performance report styled with ReportLab containing KPIs, category share, product velocity, and tender distributions.
- **Reports UI (`ui/reports_view.py`)**:
  - Quick period presets (`Today`, `Yesterday`, `Last 7 Days`, `Last 30 Days`, `This Month`, `All Time`, `Custom Range`).
  - Top 5-card KPI strip with live currency metrics.
  - Tab 1: Matplotlib dual-axis sales revenue and volume time-series trend chart with statistical summary cards.
  - Tab 2: Category distribution donut chart and itemized data table.
  - Tab 3: Top-selling products ranked by turnover or units sold with profit margin badges.
  - Tab 4: Store peak-hours traffic bar chart with busiest shopping hour callout.
  - Tab 5: Tender payment distribution donut chart and summary table.
  - Export actions: CSV ledger export and Executive PDF generation with viewer preview.

## 7. Milestone 9 Implementation Summary — AI Demand Forecasting & Assistant
- **Forecasting Service Layer (`ai/forecasting_service.py`)**:
  - Statistical consumption tracking: Average Daily Consumption (ADC) over 30-day continuous observation periods.
  - **Scikit-learn `LinearRegression`**: Fits daily sales series to identify consumption velocity slopes (Accelerating, Steady, Declining).
  - **Safety Stock & Reorder Point (ROP)**: Models lead-time demand $(ADC \times L) + (Z \times \sigma_d \times \sqrt{L})$ with 95% service factor.
  - **Stockout Risk Classification**: Categorizes products into `OUT_OF_STOCK`, `CRITICAL`, `REORDER_NOW`, `OPTIMAL`, and `OVERSTOCKED`.
  - **7-Day Forward Projections**: Generates linear trend forward predictions for visualization.
  - **Human-in-the-Loop Approval**: Enforces owner review via `ReceiveStockDialog` before modifying stock quantities or creating movement records.
- **Offline AI Assistant (`ai/assistant_service.py`)**:
  - 100% offline natural-language parser for turnover, stockouts, low inventory, individual product queries, replenishment budgets, best-sellers, and store peak hours.
  - Generates rich Markdown responses with suggested interactive follow-up chips.
- **UI Workspace (`ui/ai_view.py`)**:
  - Tab 1: **Smart Replenishment Advisor** with KPI strip, risk-level filters, product table with one-click `🛒 Restock` approval buttons, and embedded Matplotlib 7-day forward demand projection canvas.
  - Tab 2: **Offline AI Shop Assistant** with styled chat bubbles, quick-prompt chips, and instant offline responses.

## 8. Milestone 10 Implementation Summary — Settings, Backups, Packaging & Verification
- **Application Settings Engine (`modules/settings_service.py`)**:
  - `StoreProfile`: Shop name, address, contact phone, GSTIN/tax identification, currency symbol, default tax rate %, barcode scanner suffix, low-stock threshold, and receipt footer message.
  - `change_admin_password`: Validates old credentials and applies salted PBKDF2-HMAC-SHA256 password hashing (100,000 iterations).
- **Database Backup & Disaster Recovery (`database/backup_service.py`)**:
  - Atomic online SQLite backup using `conn.backup(pages=-1)` saving to `%LOCALAPPDATA%\SmartGrocery\backups\`.
  - `verify_backup`: Executes `PRAGMA integrity_check;` and verifies all 7 relational tables exist.
  - `restore_backup`: Safe disaster recovery protocol: verifies backup integrity, creates automatic pre-restore safety snapshot of active DB, overwrites active DB file, and flushes `-wal` and `-shm` journals.
- **UI Settings View (`ui/settings_view.py`)**:
  - Tab 1: Store Profile & Invoicing Preferences form.
  - Tab 2: Database Backup & Recovery with instant backup creation, backups listing table, and one-click disaster recovery.
  - Tab 3: Security & Administrator Profile with PBKDF2 password updates.
  - Tab 4: System Information & Runtime Diagnostics.
- **Packaging & Windows Installer**:
  - `smart_grocery.spec`: PyInstaller 6 specification bundling Python 3.14 + PySide6 + SQLite + ReportLab + Pandas + Matplotlib + Scikit-Learn + Assets.
  - `installer/smart_grocery_setup.iss`: Inno Setup 6 script generating standalone Windows 10/11 installer (`SmartGrocery_v1.0.0_Windows_Setup.exe`) preserving `%LOCALAPPDATA%\SmartGrocery\` data across upgrades.
  - `build_app.py`: End-to-end build runner with automated regression test gate.
- **Automated Verification**:
  - 75/75 automated unit and UI integration tests passing across all 10 milestones (0 failures, 0 errors).
