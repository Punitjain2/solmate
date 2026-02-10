import sqlite3
from pathlib import Path

# Database path
DB_PATH = Path(__file__).parent / "shoeshop.db"

def get_conn():
    """Return a connection to the shoeshop database with foreign keys enabled."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def initialize_db():
    """Create tables for Products, Inventory, and InventoryTransaction."""
    conn = get_conn()
    cur = conn.cursor()

    # Users table (for authentication)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Product table (with soft delete support)
    # Note: Existing database uses 'id' as primary key, not 'product_id'
    # This CREATE TABLE will only create if table doesn't exist
    # If table exists, it keeps the existing structure with 'id'
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            brand TEXT,
            size TEXT,
            category TEXT,
            supplier TEXT,
            barcode TEXT,
            cost REAL,
            price REAL NOT NULL,
            mrp REAL,
            quantity INTEGER,
            image_path TEXT,
            deleted INTEGER DEFAULT 0,
            deleted_at TIMESTAMP NULL
        );
    """)

    # Migration: Add deleted columns to existing Products table if they don't exist
    try:
        cur.execute("ALTER TABLE Products ADD COLUMN deleted INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # Column already exists
    
    try:
        cur.execute("ALTER TABLE Products ADD COLUMN deleted_at TIMESTAMP NULL")
    except sqlite3.OperationalError:
        pass  # Column already exists

    # Inventory table (fixed foreign key reference - uses id from Products)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Inventory (
            product_id INTEGER PRIMARY KEY,
            quantity INTEGER DEFAULT 0,
            FOREIGN KEY (product_id) REFERENCES Products (id) ON DELETE CASCADE
        );
    """)

    # Inventory Transaction table (fixed foreign key reference - uses id from Products)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS InventoryTransaction (
            trans_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            change_qty INTEGER NOT NULL,
            reason TEXT,
            admin_id INTEGER,
            trans_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES Products (id)
        );
    """)

    conn.commit()
    conn.close()
    print("✅ Database initialized successfully!")


def add_product(sku, name, brand, size, color, price, mrp, initial_qty=0, image_path=None):
    """Insert a new product and initial inventory record.
    Note: color parameter is accepted for compatibility but Products table uses category instead.
    """
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (auto-increment)
        # Products table has: id, sku, name, brand, size, category, supplier, barcode, cost, price, mrp, quantity, image_path
        # Map color to category for compatibility
        category = color if color else None
        cur.execute("""
            INSERT INTO Products (sku, name, brand, size, category, price, mrp, quantity, image_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (sku, name, brand, size, category, price, mrp, int(initial_qty), image_path))
        product_id = cur.lastrowid

        # Also update Inventory table for consistency
        cur.execute("""
            INSERT OR REPLACE INTO Inventory (product_id, quantity)
            VALUES (?, ?)
        """, (product_id, int(initial_qty)))

        conn.commit()
        print(f"🆕 Product added successfully (ID: {product_id})")
        return product_id
    except Exception as e:
        conn.rollback()
        print("❌ Error:", e)
        raise
    finally:
        conn.close()


def get_product(product_id):
    """Fetch a product with its inventory quantity."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (existing schema)
        cur.execute("""
            SELECT p.*, 
                   COALESCE(i.quantity, p.quantity, 0) AS quantity, 
                   p.id AS product_id
            FROM Products p
            LEFT JOIN Inventory i ON p.id = i.product_id
            WHERE p.id = ?
        """, (product_id,))
        row = cur.fetchone()
        if row:
            row_dict = dict(row)
            # Ensure both 'id' and 'product_id' are available
            if 'product_id' not in row_dict:
                row_dict['product_id'] = row_dict.get('id')
            return row_dict
        return None
    finally:
        conn.close()


def change_inventory(product_id, delta, reason='Manual change', admin_id=None):
    """Record an inventory transaction and update the stock quantity."""
    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO InventoryTransaction (product_id, change_qty, reason, admin_id)
            VALUES (?, ?, ?, ?)
        """, (product_id, int(delta), reason, admin_id))

        cur.execute("""
            INSERT OR IGNORE INTO Inventory (product_id, quantity)
            VALUES (?, 0)
        """, (product_id,))

        cur.execute("""
            UPDATE Inventory SET quantity = quantity + ?
            WHERE product_id = ?
        """, (int(delta), product_id))

        conn.commit()
        print("♻️ Inventory updated successfully.")
    except Exception as e:
        conn.rollback()
        print("❌ Error:", e)
        raise
    finally:
        conn.close()
# db.py — add these helpers near other functions

def get_products():
    """Return a list of all active (non-deleted) products with their inventory."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (existing schema) and map to product_id for compatibility
        # Products table has its own quantity column, prefer Inventory table's quantity if available
        cur.execute("""
            SELECT p.*, 
                   COALESCE(i.quantity, p.quantity, 0) AS quantity, 
                   p.id AS product_id
            FROM Products p
            LEFT JOIN Inventory i ON p.id = i.product_id
            WHERE p.deleted = 0 OR p.deleted IS NULL
            ORDER BY p.id;
        """)
        rows = cur.fetchall()
        # Convert to list of dicts for easier handling, ensuring both 'id' and 'product_id' exist
        result = []
        for row in rows:
            row_dict = dict(row)
            # Ensure both 'id' and 'product_id' are available for compatibility
            if 'product_id' not in row_dict:
                row_dict['product_id'] = row_dict.get('id')
            if 'id' not in row_dict:
                row_dict['id'] = row_dict.get('product_id')
            result.append(row_dict)
        return result
    finally:
        conn.close()


def create_order(order_number, customer_id, admin_id, items, tax=0.0, discount=0.0):
    """
    Create an order and order items atomically.
    items: list of dicts [{'product_id': int, 'quantity': int, 'unit_price': float}, ...]
    This will:
      - insert into Orders
      - insert into OrderItem (if table exists)
      - record InventoryTransaction and update Inventory via change_inventory()
    
    Note: Uses existing Orders table schema: id, order_no, customer_name, total, status, created_at
    """
    conn = get_conn()
    try:
        cur = conn.cursor()

        # Use existing Orders table schema: id, order_no, customer_name, total, status, created_at
        # Don't try to create or modify the table, just work with what exists
        
        # create OrderItem table if not exists (optional, may not be used)
        try:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS OrderItem (
                    order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER,
                    product_id INTEGER,
                    quantity INTEGER,
                    unit_price REAL,
                    subtotal REAL,
                    FOREIGN KEY(order_id) REFERENCES Orders(id),
                    FOREIGN KEY(product_id) REFERENCES Products(id)
                )
            """)
        except sqlite3.OperationalError:
            pass  # Table creation failed, continue without it

        # compute totals
        total = sum(int(it['quantity']) * float(it['unit_price']) for it in items)
        total_after = total + float(tax) - float(discount)
        
        # Convert customer_id to customer_name (use a default if needed)
        customer_name = f"Customer {customer_id}" if customer_id else "Walk-in Customer"

        # insert order using existing schema (id, order_no, customer_name, total, status, created_at)
        # Use order_no (not order_number) to match existing table
        cur.execute("""
            INSERT INTO Orders (order_no, customer_name, total, status)
            VALUES (?, ?, ?, ?)
        """, (order_number, customer_name, total_after, 'completed'))
        order_id = cur.lastrowid

        # insert items into OrderItem table (if it exists)
        for it in items:
            product_id = int(it['product_id'])
            qty = int(it['quantity'])
            unit_price = float(it['unit_price'])
            subtotal = qty * unit_price

            try:
                cur.execute("""
                    INSERT INTO OrderItem (order_id, product_id, quantity, unit_price, subtotal)
                    VALUES (?, ?, ?, ?, ?)
                """, (order_id, product_id, qty, unit_price, subtotal))
            except sqlite3.OperationalError:
                pass  # OrderItem table doesn't exist, skip

            # record inventory transaction (if table exists)
            try:
                cur.execute("""
                    INSERT INTO InventoryTransaction (product_id, change_qty, reason, admin_id)
                    VALUES (?, ?, ?, ?)
                """, (product_id, -qty, f"Sale (order {order_number})", admin_id))
            except sqlite3.OperationalError:
                pass  # InventoryTransaction table doesn't exist, skip

            # ensure inventory exists and update quantity
            try:
                cur.execute("INSERT OR IGNORE INTO Inventory (product_id, quantity) VALUES (?, 0)", (product_id,))
                cur.execute("UPDATE Inventory SET quantity = quantity - ? WHERE product_id = ?", (qty, product_id))
            except sqlite3.OperationalError:
                # Also update Products table quantity if Inventory table doesn't exist
                try:
                    cur.execute("UPDATE Products SET quantity = quantity - ? WHERE id = ?", (qty, product_id))
                except sqlite3.OperationalError:
                    pass

        conn.commit()
        return order_id
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_orders():
    """Return a list of all orders from the Orders table."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use existing Orders table schema: id, order_no, customer_name, total, status, created_at
        cur.execute("""
            SELECT id, order_no, created_at, customer_name, total, status
            FROM Orders
            ORDER BY id DESC
        """)
        rows = cur.fetchall()
        # Convert to list of dicts for easier handling
        result = []
        for row in rows:
            result.append({
                'id': row[0],
                'order_id': row[0],
                'order_no': row[1] or '',
                'order_number': row[1] or '',
                'created_at': row[2] or '',
                'date': row[2] or '',
                'customer_name': row[3] or '',
                'customer': row[3] or '',
                'total': row[4] or 0.0,
                'amount': row[4] or 0.0,
                'status': row[5] or 'completed'
            })
        return result
    finally:
        conn.close()


# User authentication functions
def _ensure_schema():
    """Ensure database schema exists (creates tables if they don't exist)."""
    initialize_db()


def authenticate(username, password):
    """Authenticate user with username and password. Returns (success, user_info)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Ensure users table exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        
        # Try to find user
        cur.execute("SELECT id, username FROM users WHERE username = ? AND password = ?", 
                   (username, password))
        user = cur.fetchone()
        
        if user:
            return True, {'id': user[0], 'username': user[1]}
        else:
            return False, None
    finally:
        conn.close()


def _get_conn():
    """Alias for get_conn() for compatibility."""
    return get_conn()


# Product deletion functions
def delete_product(product_id):
    """Soft delete a product (marks as deleted but keeps in database)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (existing schema)
        cur.execute("""
            UPDATE Products 
            SET deleted = 1, deleted_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (product_id,))
        conn.commit()
        return cur.rowcount > 0
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def permanently_delete_product(product_id):
    """Permanently delete a product from database."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Delete related records first (inventory, transactions, order items)
        # Handle tables that might not exist yet
        try:
            cur.execute("DELETE FROM OrderItem WHERE product_id = ?", (product_id,))
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        try:
            cur.execute("DELETE FROM InventoryTransaction WHERE product_id = ?", (product_id,))
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        try:
            cur.execute("DELETE FROM Inventory WHERE product_id = ?", (product_id,))
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        # Delete the product (use id, not product_id)
        cur.execute("DELETE FROM Products WHERE id = ?", (product_id,))
        conn.commit()
        return cur.rowcount > 0
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_all_products():
    """Soft delete all products."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE Products 
            SET deleted = 1, deleted_at = CURRENT_TIMESTAMP
            WHERE deleted = 0 OR deleted IS NULL
        """)
        conn.commit()
        return cur.rowcount
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def permanently_delete_all_products():
    """Permanently delete all products from database."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Delete all related records (handle tables that might not exist)
        try:
            cur.execute("DELETE FROM OrderItem")
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        try:
            cur.execute("DELETE FROM InventoryTransaction")
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        try:
            cur.execute("DELETE FROM Inventory")
        except sqlite3.OperationalError:
            pass  # Table doesn't exist yet, skip
        
        cur.execute("DELETE FROM Products")
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_deleted_products():
    """Get list of all soft-deleted products."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (existing schema) and map to product_id for compatibility
        cur.execute("""
            SELECT p.*, p.id AS product_id
            FROM Products p
            WHERE p.deleted = 1
            ORDER BY p.deleted_at DESC;
        """)
        rows = cur.fetchall()
        result = []
        for row in rows:
            row_dict = dict(row)
            # Ensure both 'id' and 'product_id' are available for compatibility
            if 'product_id' not in row_dict:
                row_dict['product_id'] = row_dict.get('id')
            if 'id' not in row_dict:
                row_dict['id'] = row_dict.get('product_id')
            result.append(row_dict)
        return result
    finally:
        conn.close()


def restore_product(product_id):
    """Restore a soft-deleted product."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Use id (existing schema)
        cur.execute("""
            UPDATE Products 
            SET deleted = 0, deleted_at = NULL
            WHERE id = ?
        """, (product_id,))
        conn.commit()
        return cur.rowcount > 0
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()


def restore_all_products():
    """Restore all soft-deleted products."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE Products 
            SET deleted = 0, deleted_at = NULL
            WHERE deleted = 1
        """)
        conn.commit()
        return cur.rowcount
    except Exception as e:
        conn.rollback()
        raise
    finally:
        conn.close()
