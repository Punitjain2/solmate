import os
from db import get_connection, init_db, seed_db, get_all_shoes, get_shoe_details, get_inventory_for_shoe, add_shoe

BASE = os.path.dirname(__file__)
SCHEMA = os.path.join(BASE, "db_schema.sql")
SAMPLE = os.path.join(BASE, "sample_data.sql")

def init_and_seed(conn):
    init_db(conn, SCHEMA)
    seed_db(conn, SAMPLE)
    print("Database initialized and seeded.")

def list_shoes(conn):
    rows = get_all_shoes(conn)
    if not rows:
        print("No shoes found.")
        return
    for r in rows:
        print(f"{r['id']}: {r['name']} — {r['brand']} — {r['gender']} — ${r['price']:.2f}")

def view_shoe(conn):
    try:
        shoe_id = int(input("Enter shoe id: ").strip())
    except ValueError:
        print("Invalid id.")
        return
    shoe = get_shoe_details(conn, shoe_id)
    if not shoe:
        print("Shoe not found.")
        return
    print(f"{shoe['id']}: {shoe['name']} — {shoe['brand']} — {shoe['gender']} — ${shoe['price']:.2f}")
    if shoe['description']:
        print("Description:", shoe['description'])
    inv = get_inventory_for_shoe(conn, shoe_id)
    if inv:
        print("Inventory (size: qty):")
        for row in inv:
            print(f"  {row['size']}: {row['quantity']}")
    else:
        print("No inventory records.")

def add_shoe_cli(conn):
    name = input("Name: ").strip()
    brand = input("Brand: ").strip()
    gender = input("Gender: ").strip()
    try:
        price = float(input("Price: ").strip())
    except ValueError:
        print("Invalid price.")
        return
    description = input("Description: ").strip()
    sizes = []
    print("Enter sizes and quantities (empty size to finish). Example size: 9.0")
    while True:
        s = input("Size: ").strip()
        if not s:
            break
        try:
            size = float(s)
            qty = int(input("Quantity: ").strip())
        except ValueError:
            print("Invalid size or quantity, try again.")
            continue
        sizes.append((size, qty))
    shoe_id = add_shoe(conn, name, brand, gender, price, description, sizes)
    print(f"Added shoe with id {shoe_id}.")

def main():
    conn = get_connection()
    try:
        while True:
            print("\nCommands: initseed | list | view | add | quit")
            cmd = input("Enter command: ").strip().lower()
            if cmd == "initseed":
                init_and_seed(conn)
            elif cmd == "list":
                list_shoes(conn)
            elif cmd == "view":
                view_shoe(conn)
            elif cmd == "add":
                add_shoe_cli(conn)
            elif cmd in ("quit", "exit"):
                break
            else:
                print("Unknown command.")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
