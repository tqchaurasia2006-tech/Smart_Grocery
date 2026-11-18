"""Application stylesheet definitions for Smart Grocery.

Provides a clean, modern, professional desktop aesthetic tailored for
grocery retail and point-of-sale operations.
"""

APP_STYLESHEET = """
/* Global Application Reset & Typography */
QWidget {
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Roboto', sans-serif;
    font-size: 13px;
    color: #1E293B;
}

QMainWindow {
    background-color: #F8FAFC;
}

/* Sidebar Container */
#SidebarWidget {
    background-color: #0F172A;
    border-right: 1px solid #1E293B;
}

/* Sidebar Brand Header */
#SidebarLogoLabel {
    font-size: 15px;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: 0.5px;
}

#SidebarSubLabel {
    font-size: 10px;
    font-weight: 500;
    color: #94A3B8;
}

#SidebarBrandFrame {
    border-bottom: 1px solid #1E293B;
    padding-bottom: 8px;
}

/* Navigation Buttons */
QPushButton.nav-btn {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid transparent;
    border-radius: 6px;
    text-align: left;
    padding: 7px 10px;
    font-size: 12px;
    font-weight: 500;
    margin: 1px 2px;
}

QPushButton.nav-btn:hover {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
}

QPushButton.nav-btn:checked {
    background-color: #0F766E;
    color: #FFFFFF;
    font-weight: 600;
    border: 1px solid #14B8A6;
}

QPushButton.nav-btn:focus {
    outline: none;
}

/* Sidebar Footer / User Profile */
#SidebarUserFrame {
    border-top: 1px solid #1E293B;
    padding-top: 8px;
}

#SidebarUserName {
    font-size: 11px;
    font-weight: 600;
    color: #F1F5F9;
}

#SidebarUserRole {
    font-size: 10px;
    color: #64748B;
}

/* Main Content Area */
#ContentArea {
    background-color: #F8FAFC;
}

/* Scroll Area */
QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollArea > QWidget > QWidget {
    background-color: transparent;
}

/* Content Headers */
#HeaderTitle {
    font-size: 24px;
    font-weight: 700;
    color: #0F172A;
}

#HeaderSubtitle {
    font-size: 13px;
    color: #64748B;
}

/* Offline-Ready Badge */
#OfflinePill {
    background-color: #ECFDF5;
    color: #065F46;
    border: 1px solid #A7F3D0;
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 600;
}

/* Summary Metric Cards */
QFrame.metric-card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 16px;
}

QFrame.metric-card:hover {
    border-color: #CBD5E1;
}

QLabel.card-title {
    font-size: 11px;
    font-weight: 700;
    color: #64748B;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

QLabel.card-value {
    font-size: 22px;
    font-weight: 800;
    color: #0F172A;
}

QLabel.card-subtext {
    font-size: 11px;
    color: #64748B;
}

QLabel.card-demo-badge {
    background-color: #CCFBF1;
    color: #0F766E;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.5px;
}

/* Section Cards */
QFrame.section-card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 20px;
}

QLabel.section-heading {
    font-size: 15px;
    font-weight: 700;
    color: #0F172A;
}

QLabel.section-description {
    font-size: 12px;
    color: #64748B;
}

/* Roadmap / Feature Pills */
QFrame.milestone-badge {
    background-color: #F1F5F9;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    padding: 8px 12px;
}

/* Informational Notice Banner */
#NoticeBanner {
    background-color: #FFFBEB;
    border: 1px solid #FDE68A;
    border-radius: 8px;
    padding: 12px 16px;
}

#NoticeBannerText {
    color: #92400E;
    font-size: 12px;
    font-weight: 500;
}

/* In-Development Module Placeholder View */
#PlaceholderView {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 40px;
}

#PlaceholderTitle {
    font-size: 20px;
    font-weight: 700;
    color: #0F172A;
}

#PlaceholderMilestoneTag {
    background-color: #E0F2FE;
    color: #0369A1;
    border: 1px solid #BAE6FD;
    border-radius: 12px;
    padding: 4px 14px;
    font-size: 11px;
    font-weight: 600;
}

#PlaceholderDesc {
    font-size: 13px;
    color: #475569;
    line-height: 1.6;
}

/* Status Bar */
QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid #E2E8F0;
    color: #64748B;
    font-size: 11px;
    padding: 2px 8px;
}

QStatusBar::item {
    border: none;
}

/* Modern Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #F1F5F9;
    width: 8px;
    margin: 0px 0px 0px 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    height: 0px;
    border: none;
}

/* ---------------------------------------------------------
   Button System
--------------------------------------------------------- */
QPushButton.primary-btn {
    background-color: #0D9488;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
    font-size: 12.5px;
    min-height: 32px;
}

QPushButton.primary-btn:hover {
    background-color: #0F766E;
}

QPushButton.primary-btn:pressed {
    background-color: #115E59;
}

QPushButton.secondary-btn {
    background-color: #FFFFFF;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
    font-size: 12.5px;
    min-height: 32px;
}

QPushButton.secondary-btn:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}

QPushButton.danger-btn {
    background-color: #FEE2E2;
    color: #991B1B;
    border: 1px solid #FECACA;
    border-radius: 6px;
    padding: 5px 12px;
    font-weight: 600;
    font-size: 11.5px;
    min-height: 30px;
}

QPushButton.danger-btn:hover {
    background-color: #FCA5A5;
    color: #7F1D1D;
}

QPushButton.table-btn {
    background-color: #F1F5F9;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
    min-height: 22px;
}

QPushButton.table-btn:hover {
    background-color: #E2E8F0;
    border-color: #94A3B8;
}

QPushButton.table-btn-danger {
    background-color: #FEE2E2;
    color: #991B1B;
    border: 1px solid #FECACA;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
    min-height: 22px;
}

QPushButton.table-btn-danger:hover {
    background-color: #FCA5A5;
    color: #7F1D1D;
}

/* ---------------------------------------------------------
   Form Controls: Input Fields, Dropdowns, Spinners
--------------------------------------------------------- */
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 12.5px;
    color: #0F172A;
}

QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {
    border-color: #0D9488;
    background-color: #FFFFFF;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    selection-background-color: #F1F5F9;
    selection-color: #0F172A;
    padding: 4px;
}

/* ---------------------------------------------------------
   Tables & Data Grid
--------------------------------------------------------- */
QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    gridline-color: #F1F5F9;
    outline: none;
}

QTableWidget::item {
    padding: 4px 8px;
    border-bottom: 1px solid #F1F5F9;
    color: #1E293B;
    font-size: 12px;
}

QTableWidget::item:selected {
    background-color: #F0FDFA;
    color: #0F766E;
}

QHeaderView::section {
    background-color: #F8FAFC;
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 6px 8px;
    border: none;
    border-bottom: 2px solid #E2E8F0;
    border-right: 1px solid #F1F5F9;
}

/* Dialogs */
QDialog {
    background-color: #FFFFFF;
}

/* ---------------------------------------------------------
   POS Billing Interface Components
--------------------------------------------------------- */
#POSRegisterFrame {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    padding: 0px;
}

#PayableTotalBanner {
    background-color: #0F172A;
    border-radius: 8px;
    padding: 8px 14px;
}

#PayableTotalLabel {
    font-size: 22px;
    font-weight: 800;
    color: #10B981;
}

QPushButton.payment-btn {
    background-color: #F8FAFC;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
    font-weight: 600;
    min-height: 32px;
}

QPushButton.payment-btn:hover {
    background-color: #F1F5F9;
    border-color: #0D9488;
}

QPushButton.payment-btn:checked {
    background-color: #0D9488;
    color: #FFFFFF;
    border-color: #0F766E;
}

QPushButton.checkout-btn {
    background-color: #059669;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 700;
    min-height: 28px;
    max-height: 44px;
}

QPushButton.checkout-btn:hover {
    background-color: #047857;
}

QPushButton.checkout-btn:pressed {
    background-color: #065F46;
}

/* ---------------------------------------------------------
   Tab Widget & Navigation Bars
--------------------------------------------------------- */
QTabWidget::pane {
    border: 1px solid #E2E8F0;
    background-color: #FFFFFF;
    border-radius: 8px;
}

QTabBar::tab {
    background-color: #F1F5F9;
    color: #475569;
    font-size: 13px;
    font-weight: 600;
    padding: 10px 18px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
    border: 1px solid #E2E8F0;
    border-bottom: none;
}

QTabBar::tab:hover {
    background-color: #E2E8F0;
    color: #0F172A;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #0D9488;
    border-bottom: 2px solid #0D9488;
}

QDateEdit {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
    color: #0F172A;
}

QDateEdit:focus {
    border-color: #0D9488;
}

QDateEdit::drop-down {
    border: none;
    width: 20px;
}

#BarcodeSearchBox {
    background-color: #FFFFFF;
    border: 2px solid #0D9488;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 14px;
    font-weight: 500;
}
"""
