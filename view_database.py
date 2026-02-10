"""
Database Viewer - View all data from shoeshop.db
Run this script to see all data in the database
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "shoeshop.db")

def print_table(rows, headers, title):
    """Print table in formatted way"""
    if not rows:
        print(f"\n{title}: (Empty)")
        return
    
    print(f"\n{'='*100}")
    print(f"{title} - {len(rows)} rows")
    print(f"{'='*100}")
    
    # Calculate column widths
    col_widths = [len(str(h)) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            if i < len(col_widths):
                # Handle encoding issues by replacing problematic characters
                val_str = str(val) if val is not None else ""
                try:
                    val_str.encode('cp1252')
                except UnicodeEncodeError:
                    # Replace problematic characters
                    val_str = val_str.encode('ascii', 'replace').decode('ascii')
                col_widths[i] = max(col_widths[i], len(val_str))
    
    # Print header
    header_row = " | ".join(str(h).ljust(col_widths[i]) for i, h in enumerate(headers))
    print(header_row)
    print("-" * len(header_row))
    
    # Print rows
    for row in rows:
        row_values = []
        for i, val in enumerate(row):
            if val is not None:
                val_str = str(val)
                try:
                    val_str.encode('cp1252')
                except UnicodeEncodeError:
                    val_str = val_str.encode('ascii', 'replace').decode('ascii')
                row_values.append(val_str.ljust(col_widths[i]))
            else:
                row_values.append("NULL".ljust(col_widths[i]))
        row_str = " | ".join(row_values)
        print(row_str)

def view_table(conn, table_name):
    """View all data from a table"""
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT * FROM {table_name}")
        rows = cursor.fetchall()
        
        if not rows:
            print(f"\n{table_name.upper()} Table: (Empty)")
            return
        
        # Get column names
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [col[1] for col in cursor.fetchall()]
        
        print_table(rows, columns, f"{table_name.upper()} TABLE")
        
    except Exception as e:
        print(f"Error viewing {table_name}: {e}")

def main():
    if not os.path.exists(DB_PATH):
        print(f"Database file not found at: {DB_PATH}")
        input("\nPress Enter to exit...")
        return
    
    print("="*100)
    print(" " * 35 + "SHOESHOP DATABASE VIEWER")
    print("="*100)
    print(f"Database Location: {DB_PATH}")
    print("="*100)
    
    try:
        conn = sqlite3.connect(DB_PATH)
        
        # View all tables
        tables = ['products', 'orders', 'order_items', 'users', 'sessions']
        
        for table in tables:
            view_table(conn, table)
        
        # Summary statistics
        print(f"\n{'='*100}")
        print(" " * 40 + "DATABASE SUMMARY")
        print(f"{'='*100}")
        
        cursor = conn.cursor()
        
        # Products count
        cursor.execute("SELECT COUNT(*) FROM products WHERE deleted = 0 OR deleted IS NULL")
        active_products = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM products WHERE deleted = 1")
        deleted_products = cursor.fetchone()[0]
        print(f"\nPRODUCTS:")
        print(f"   Active Products: {active_products}")
        print(f"   Deleted Products: {deleted_products}")
        print(f"   Total Products: {active_products + deleted_products}")
        
        # Orders count
        cursor.execute("SELECT COUNT(*) FROM orders")
        total_orders = cursor.fetchone()[0]
        cursor.execute("SELECT IFNULL(SUM(total), 0) FROM orders")
        total_revenue = cursor.fetchone()[0]
        print(f"\nORDERS:")
        print(f"   Total Orders: {total_orders}")
        print(f"   Total Revenue: ${float(total_revenue):.2f}")
        
        # Users count
        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]
        print(f"\nUSERS:")
        print(f"   Total Users: {total_users}")
        
        # Sessions count
        cursor.execute("SELECT COUNT(*) FROM sessions")
        total_sessions = cursor.fetchone()[0]
        print(f"\nSESSIONS:")
        print(f"   Total Sessions: {total_sessions}")
        
        conn.close()
        
        print(f"\n{'='*100}")
        print(" " * 40 + "View complete!")
        print(f"{'='*100}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    
    input("\nPress Enter to exit...")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nExiting...")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        input("\nPress Enter to exit...")
