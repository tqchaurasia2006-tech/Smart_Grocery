"""Sample demo data generator for Smart Grocery.

Populates realistic grocery products across common retail categories and
generates 14 days of realistic sales history so the POS, analytics graphs,
sales ledger, and AI demand forecasting can be explored immediately.

Usage:
    python seed_demo_data.py [--days 14] [--clear]
"""

import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import random
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.connection import DatabaseManager
from database.repository import initialize_database
from modules.product_service import ProductService, ValidationError
from modules.billing_service import BillingService, Cart


DEMO_PRODUCTS = [
    {
        "name": "Full Cream Fresh Milk 1L",
        "barcode": "8901030000010",
        "category": "Dairy & Eggs",
        "cost_price": Decimal("55.00"),
        "selling_price": Decimal("66.00"),
        "unit": "liter",
        "initial_stock": Decimal("35.0"),
        "reorder_level": Decimal("15.0"),
    },
    {
        "name": "Fresh Malai Paneer 200g",
        "barcode": "8901030000027",
        "category": "Dairy & Eggs",
        "cost_price": Decimal("75.00"),
        "selling_price": Decimal("90.00"),
        "unit": "packet",
        "initial_stock": Decimal("20.0"),
        "reorder_level": Decimal("8.0"),
    },
    {
        "name": "Whole Wheat Chakki Atta 5kg",
        "barcode": "8901030000034",
        "category": "Grains, Rice & Flour",
        "cost_price": Decimal("210.00"),
        "selling_price": Decimal("250.00"),
        "unit": "bag",
        "initial_stock": Decimal("40.0"),
        "reorder_level": Decimal("10.0"),
    },
    {
        "name": "Premium Royal Basmati Rice 1kg",
        "barcode": "8901030000041",
        "category": "Grains, Rice & Flour",
        "cost_price": Decimal("95.00"),
        "selling_price": Decimal("120.00"),
        "unit": "kg",
        "initial_stock": Decimal("45.0"),
        "reorder_level": Decimal("12.0"),
    },
    {
        "name": "Unpolished Toor Dal 1kg",
        "barcode": "8901030000058",
        "category": "Pulses & Lentils",
        "cost_price": Decimal("135.00"),
        "selling_price": Decimal("165.00"),
        "unit": "kg",
        "initial_stock": Decimal("28.0"),
        "reorder_level": Decimal("10.0"),
    },
    {
        "name": "Refined Sunflower Oil 1L Pouch",
        "barcode": "8901030000065",
        "category": "Edible Oils & Ghee",
        "cost_price": Decimal("110.00"),
        "selling_price": Decimal("135.00"),
        "unit": "liter",
        "initial_stock": Decimal("30.0"),
        "reorder_level": Decimal("8.0"),
    },
    {
        "name": "Pure Desi Cow Ghee 500ml",
        "barcode": "8901030000072",
        "category": "Edible Oils & Ghee",
        "cost_price": Decimal("295.00"),
        "selling_price": Decimal("350.00"),
        "unit": "jar",
        "initial_stock": Decimal("16.0"),
        "reorder_level": Decimal("5.0"),
    },
    {
        "name": "Refined Iodized Salt 1kg",
        "barcode": "8901030000089",
        "category": "Spices & Seasonings",
        "cost_price": Decimal("20.00"),
        "selling_price": Decimal("28.00"),
        "unit": "packet",
        "initial_stock": Decimal("60.0"),
        "reorder_level": Decimal("20.0"),
    },
    {
        "name": "Organic Turmeric Powder 200g",
        "barcode": "8901030000096",
        "category": "Spices & Seasonings",
        "cost_price": Decimal("36.00"),
        "selling_price": Decimal("48.00"),
        "unit": "packet",
        "initial_stock": Decimal("25.0"),
        "reorder_level": Decimal("8.0"),
    },
    {
        "name": "Digestive High Fiber Biscuits 250g",
        "barcode": "8901030000102",
        "category": "Packaged Foods & Snacks",
        "cost_price": Decimal("30.00"),
        "selling_price": Decimal("40.00"),
        "unit": "packet",
        "initial_stock": Decimal("50.0"),
        "reorder_level": Decimal("15.0"),
    },
    {
        "name": "Instant Masala Noodles 4-Pack",
        "barcode": "8901030000119",
        "category": "Packaged Foods & Snacks",
        "cost_price": Decimal("48.00"),
        "selling_price": Decimal("60.00"),
        "unit": "pack",
        "initial_stock": Decimal("45.0"),
        "reorder_level": Decimal("12.0"),
    },
    {
        "name": "Premium CTC Assam Tea 500g",
        "barcode": "8901030000126",
        "category": "Beverages & Tea/Coffee",
        "cost_price": Decimal("185.00"),
        "selling_price": Decimal("225.00"),
        "unit": "packet",
        "initial_stock": Decimal("30.0"),
        "reorder_level": Decimal("8.0"),
    },
    {
        "name": "Refined White Sugar 1kg",
        "barcode": "8901030000133",
        "category": "Grains, Rice & Flour",
        "cost_price": Decimal("38.00"),
        "selling_price": Decimal("46.00"),
        "unit": "kg",
        "initial_stock": Decimal("75.0"),
        "reorder_level": Decimal("20.0"),
    },
    {
        "name": "Active Wheel Detergent Powder 1kg",
        "barcode": "8901030000140",
        "category": "Cleaning & Household",
        "cost_price": Decimal("85.00"),
        "selling_price": Decimal("110.00"),
        "unit": "packet",
        "initial_stock": Decimal("35.0"),
        "reorder_level": Decimal("10.0"),
    },
    {
        "name": "Gentle Skin Soap Bar (Pack of 3)",
        "barcode": "8901030000157",
        "category": "Personal Care & Hygiene",
        "cost_price": Decimal("68.00"),
        "selling_price": Decimal("88.00"),
        "unit": "pack",
        "initial_stock": Decimal("40.0"),
        "reorder_level": Decimal("10.0"),
    },
]


def populate_demo_data(days: int = 14, clear_existing: bool = False) -> None:
    """Populate sample catalog products and realistic sales history."""
    print("=" * 70)
    print("SMART GROCERY - DEMO DATA POPULATION")
    print("=" * 70)

    db_manager = DatabaseManager()
    initialize_database(db_manager)
    product_service = ProductService(db_manager)
    billing_service = BillingService(db_manager)

    if clear_existing:
        print("[INFO] Clearing existing sales and product tables...")
        with db_manager.transaction() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA foreign_keys = OFF;")
            cursor.execute("DELETE FROM sale_items;")
            cursor.execute("DELETE FROM sales;")
            cursor.execute("DELETE FROM stock_movements;")
            cursor.execute("DELETE FROM products;")
            cursor.execute("PRAGMA foreign_keys = ON;")

    # 1. Map category names to IDs
    with db_manager.read_only() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT category_id, name FROM categories;")
        cat_map = {row["name"]: row["category_id"] for row in cursor.fetchall()}

    # 2. Insert demo products
    print(f"\n[1/3] Populating {len(DEMO_PRODUCTS)} realistic grocery products...")
    inserted_products = []
    for item in DEMO_PRODUCTS:
        cat_id = cat_map.get(item["category"])
        if not cat_id:
            cat = product_service.create_category(item["category"], "Grocery Category")
            cat_id = cat.category_id
            cat_map[item["category"]] = cat_id

        # Check if barcode already exists
        existing = product_service.get_product_by_barcode(item["barcode"])
        if existing:
            inserted_products.append(existing)
            continue

        prod = product_service.create_product(
            name=item["name"],
            category_id=cat_id,
            purchase_price=item["cost_price"],
            selling_price=item["selling_price"],
            barcode=item["barcode"],
            unit=item["unit"],
            initial_stock=item["initial_stock"] + Decimal("50.0"),  # Extra buffer for historical sales
            min_stock=item["reorder_level"],
        )
        inserted_products.append(prod)

    print(f"      Successfully cataloged {len(inserted_products)} grocery products.")

    # 3. Generate realistic sales history
    print(f"\n[2/3] Generating {days} days of realistic historical sales ledger...")
    payment_methods = ["cash", "upi", "card"]
    payment_weights = [0.45, 0.40, 0.15]

    total_sales_count = 0
    now = datetime.now()

    # Seed random for repeatable demo data
    random.seed(42)

    for day_offset in range(days, 0, -1):
        target_date = now - timedelta(days=day_offset)
        # Weekday variation (higher sales on weekends)
        is_weekend = target_date.weekday() >= 5
        daily_tx_count = random.randint(8, 15) if is_weekend else random.randint(4, 9)

        for _ in range(daily_tx_count):
            hour = random.randint(8, 21)
            minute = random.randint(0, 59)
            second = random.randint(0, 59)
            sale_time = target_date.replace(hour=hour, minute=minute, second=second)
            iso_timestamp = sale_time.strftime("%Y-%m-%d %H:%M:%S")

            # Pick 1 to 3 random items
            num_items = random.randint(1, 3)
            chosen_products = random.sample(inserted_products, num_items)

            cart = Cart()
            for p in chosen_products:
                # Refresh product stock
                refreshed = product_service.get_product_by_id(p.product_id)
                if refreshed and refreshed.stock_quantity > Decimal("2.0"):
                    qty = Decimal(random.randint(1, 2))
                    try:
                        cart.add_product(refreshed, qty)
                    except ValidationError:
                        pass

            if cart.is_empty:
                continue

            pay_method = random.choices(payment_methods, weights=payment_weights)[0]
            completed_sale = billing_service.checkout(
                cart=cart,
                payment_method=pay_method,
            )

            # Backdate sale record timestamp and stock movements to target date
            with db_manager.transaction() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE sales SET created_at = ? WHERE sale_id = ?;",
                    (iso_timestamp, completed_sale.sale_id),
                )
                cursor.execute(
                    "UPDATE stock_movements SET created_at = ? WHERE reference_id = ?;",
                    (iso_timestamp, completed_sale.invoice_number),
                )
            total_sales_count += 1

    print(f"      Generated {total_sales_count} sales transactions across {days} days.")

    print("\n[3/3] Demo data initialization complete!")
    print(f"      - Products Cataloged: {len(inserted_products)}")
    print(f"      - Transactions Recorded: {total_sales_count}")
    print("      - Ready for POS billing, analytics visualization, and AI forecasting.")
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed realistic demo data into Smart Grocery.")
    parser.add_argument("--days", type=int, default=14, help="Number of historical days to simulate (default: 14)")
    parser.add_argument("--clear", action="store_true", help="Clear existing products and sales before seeding")
    args = parser.parse_args()

    populate_demo_data(days=args.days, clear_existing=args.clear)
