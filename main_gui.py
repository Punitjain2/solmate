import os
import sys
import shutil
import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# optional Pillow import — fall back gracefully if not installed
try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except Exception:
    Image = None
    ImageTk = None
    PIL_AVAILABLE = False

import db

# New constants
SEARCH_PLACEHOLDER = "🔍 Search products..."

# New helper: try several common db function names and normalize rows to dicts
def _fetch_products_from_db():
    """63
    Returns a list of dict-like rows for products by trying several common
    function names on the db module. Normalizes sqlite3.Row (or other mapping
    rows) to plain dicts so the GUI code can safely call row.get(...)
    """
    candidate_names = (
        'get_products',
        'get_all_products',
        'get_all_shoes',
        'list_products',
        'fetch_products',
        'products',  # in case it's a property/list
    )
    fn = None
    for name in candidate_names:
        maybe = getattr(db, name, None)
        if callable(maybe):
            fn = maybe
            break
        # allow direct list if attribute is a list
        if maybe is not None and not callable(maybe):
            # assume it's already iterable of rows
            def _wrap(): return maybe
            fn = _wrap
            break

    if fn is None:
        # last resort: if db has a get_product and a products table isn't available,
        # return empty list (safer than raising here)
        return []

    try:
        rows = fn()
    except TypeError:
        # some functions may expect args; avoid calling them incorrectly
        return []

    normalized = []
    for r in rows or []:
        if isinstance(r, dict):
            normalized.append(r)
            continue
        # sqlite3.Row supports mapping protocol; try to convert to dict
        try:
            normalized.append(dict(r))
            continue
        except Exception:
            pass
        # fallback: try attribute access for typical fields
        try:
            normalized.append({
                'product_id': getattr(r, 'product_id', None),
                'sku': getattr(r, 'sku', None),
                'name': getattr(r, 'name', None),
                'brand': getattr(r, 'brand', None),
                'size': getattr(r, 'size', None),
                'price': getattr(r, 'price', None),
                'quantity': getattr(r, 'quantity', None),
                'image_path': getattr(r, 'image_path', None),
            })
        except Exception:
            # final fallback: include raw object
            normalized.append({'product_id': None, 'sku': '', 'name': str(r), 'brand': '', 'size': '', 'price': 0.0, 'quantity': 0})
    return normalized

# --- new top-level helper: fetch orders (tries multiple db function names) ---
def _fetch_orders_from_db():
    candidate_names = (
        'get_orders', 'get_all_orders', 'list_orders', 'fetch_orders', 'orders',
    )
    fn = None
    for name in candidate_names:
        maybe = getattr(db, name, None)
        if callable(maybe):
            fn = maybe
            break
        if maybe is not None and not callable(maybe):
            def _wrap(): return maybe
            fn = _wrap
            break
    if fn is None:
        return []

    try:
        rows = fn()
    except TypeError:
        return []

    normalized = []
    for r in rows or []:
        if isinstance(r, dict):
            normalized.append(r); continue
        try:
            normalized.append(dict(r)); continue
        except Exception:
            pass
        try:
            # Try to get as dict first if it's a Row object
            if hasattr(r, 'keys'):
                try:
                    row_dict = dict(r)
                    normalized.append({
                        'id': row_dict.get('id'),
                        'order_id': row_dict.get('id'),
                        'order_no': row_dict.get('order_no'),
                        'order_number': row_dict.get('order_no'),
                        'date': row_dict.get('created_at'),
                        'created_at': row_dict.get('created_at'),
                        'customer': row_dict.get('customer_name'),
                        'customer_name': row_dict.get('customer_name'),
                        'total': row_dict.get('total'),
                        'amount': row_dict.get('total'),
                        'status': row_dict.get('status'),
                    })
                    continue
                except:
                    pass
            # Fallback to attribute access
            normalized.append({
                'id': getattr(r, 'id', None),
                'order_id': getattr(r, 'id', getattr(r, 'order_id', None)),
                'order_no': getattr(r, 'order_no', getattr(r, 'order_number', '')),
                'order_number': getattr(r, 'order_no', getattr(r, 'order_number', '')),
                'date': getattr(r, 'created_at', getattr(r, 'date', '')),
                'created_at': getattr(r, 'created_at', getattr(r, 'date', '')),
                'customer': getattr(r, 'customer_name', getattr(r, 'customer', '')),
                'customer_name': getattr(r, 'customer_name', getattr(r, 'customer', '')),
                'total': getattr(r, 'total', getattr(r, 'amount', 0)),
                'amount': getattr(r, 'total', getattr(r, 'amount', 0)),
                'status': getattr(r, 'status', 'Created'),
            })
        except Exception:
            normalized.append({'order_id': None, 'order_no': '', 'date': '', 'customer': '', 'total': 0, 'status': ''})
    return normalized

def _format_date(val):
    try:
        if isinstance(val, (int, float)):
            return datetime.datetime.fromtimestamp(val).strftime("%Y-%m-%d %H:%M")
        return str(val)
    except Exception:
        return str(val)

class ShoeShopApp:
    def __init__(self, root, current_user=None):
        # initialize basics
        self.root = root
        self.root.title("SoleMate — Dashboard")
        # Start in fullscreen/maximized - FORCE IT
        try:
            # Windows
            self.root.state('zoomed')
        except:
            pass
        try:
            # Linux
            self.root.attributes('-zoomed', True)
        except:
            pass
        # Make sure it's maximized
        self.root.update_idletasks()
        try:
            self.root.state('zoomed')
        except:
            pass
        self.images_dir = os.path.join(os.path.dirname(__file__), 'images')
        os.makedirs(self.images_dir, exist_ok=True)
        self.current_user = current_user
        self.username = current_user.get('username') if isinstance(current_user, dict) else str(current_user) if current_user else None

        # THEMING / COLORS
        self.COLORS = {
            'bg': '#071021',
            'panel': '#0d1a2b',
            'accent': '#21a1f1',
            'accent_dark': '#0f7fb0',
            'muted': '#8b98a8',
            'text': '#e6eef6',
            'card': '#0f202b',
            'card_light': '#122733',
            'row_odd': '#071421',
            'row_even': '#081925',
            'selection': '#163a4f'
        }

        style = ttk.Style(self.root)
        try:
            style.theme_use('clam')
        except Exception:
            pass

        # base fonts and styles
        style.configure('.', background=self.COLORS['bg'], foreground=self.COLORS['text'], font=("Segoe UI", 10))
        style.configure("Sidebar.TFrame", background=self.COLORS['panel'])
        style.configure("Sidebar.TLabel", background=self.COLORS['panel'], foreground=self.COLORS['text'], font=("Segoe UI", 16, "bold"))
        style.configure("Sidebar.Small.TLabel", background=self.COLORS['panel'], foreground=self.COLORS['muted'], font=("Segoe UI", 9))
        style.configure("Header.TFrame", background=self.COLORS['bg'])
        style.configure("Header.Title.TLabel", background=self.COLORS['bg'], foreground=self.COLORS['text'], font=("Segoe UI", 18, "bold"))
        style.configure("Header.Sub.TLabel", background=self.COLORS['bg'], foreground=self.COLORS['muted'], font=("Segoe UI", 10))
        style.configure("Card.TFrame", background=self.COLORS['card'], relief="flat")
        style.configure("Card.Pulse.TLabel", background=self.COLORS['card'], foreground=self.COLORS['accent'], font=("Segoe UI", 20, "bold"))
        style.configure("Card.Small.TLabel", background=self.COLORS['card'], foreground=self.COLORS['muted'], font=("Segoe UI", 9))
        style.configure("Primary.TButton", foreground="white", background=self.COLORS['accent'], padding=8, font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Primary.TButton", background=[('active', self.COLORS['accent_dark'])])
        style.configure("Ghost.TButton", foreground=self.COLORS['text'], background=self.COLORS['bg'], padding=6, relief="flat")
        # ensure Accent.TButton exists (used elsewhere)
        style.configure("Accent.TButton", foreground="white", background=self.COLORS['accent'], padding=6, relief="flat")
        style.map("Accent.TButton", background=[('active', self.COLORS['accent_dark'])])
        style.configure("Treeview", background=self.COLORS['row_odd'], fieldbackground=self.COLORS['row_odd'],
                        foreground=self.COLORS['text'], rowheight=34, borderwidth=0)
        style.configure("Treeview.Heading", background=self.COLORS['card_light'], foreground=self.COLORS['muted'], font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[('selected', self.COLORS['selection'])], foreground=[('selected', 'white')])

        # Grid-like table style (with subtle separators)
        style.configure("Grid.Treeview",
                        background=self.COLORS['card'],
                        fieldbackground=self.COLORS['card'],
                        foreground=self.COLORS['text'],
                        rowheight=30,
                        bordercolor=self.COLORS['card_light'],
                        borderwidth=1)
        style.configure("Grid.Treeview.Heading",
                        background=self.COLORS['card_light'],
                        foreground=self.COLORS['text'],
                        font=("Segoe UI", 10, "bold"),
                        relief="flat",
                        bordercolor=self.COLORS['card_light'],
                        borderwidth=1)
        style.map("Grid.Treeview", background=[('selected', self.COLORS['selection'])], foreground=[('selected', 'white')])

        # (Reverted) keep original dark theme table styles only

        # LAYOUT: container / sidebar / main
        container = ttk.Frame(self.root)
        container.pack(fill="both", expand=True)

        sidebar = ttk.Frame(container, width=240, style="Sidebar.TFrame")
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        main = ttk.Frame(container, padding=12)
        main.pack(side="left", fill="both", expand=True)

        # Sidebar content (logo + nav buttons). Nav uses methods defined on self.
        logo_frame = ttk.Frame(sidebar, style="Sidebar.TFrame")
        logo_frame.pack(pady=(18,6), padx=16, fill="x")
        ttk.Label(logo_frame, text="👟 SoleMate", style="Sidebar.TLabel").pack(anchor="w")
        ttk.Label(logo_frame, text="Inventory Dashboard", style="Sidebar.Small.TLabel").pack(anchor="w", pady=(2,0))

        nav = [
            ("📊 Dashboard", self.load_products),
            ("📦 Products", self.load_products),
            ("🛒 Orders", self.show_orders),
            ("👥 Customers", self.show_customers),
        ]
        for name, cmd in nav:
            btn = ttk.Button(sidebar, text=f"  {name}", command=cmd, style="Accent.TButton")
            btn.pack(fill="x", padx=16, pady=4)

        ttk.Separator(sidebar).pack(fill="x", padx=16, pady=12)
        ttk.Button(sidebar, text="➕ Add Product", command=self.add_product, style="Accent.TButton").pack(fill="x", padx=16, pady=(8,4))
        ttk.Button(sidebar, text="💰 Create Sale", command=self.create_sale).pack(fill="x", padx=16, pady=(0,4))
        ttk.Button(sidebar, text="🗑️ Delete Selected", command=self.delete_selected_product).pack(fill="x", padx=16, pady=(0,4))
        ttk.Button(sidebar, text="♻️ Restore Deleted", command=self.show_restore_dialog).pack(fill="x", padx=16, pady=(0,4))
        ttk.Separator(sidebar).pack(fill="x", padx=16, pady=8)
        ttk.Button(sidebar, text="🚪 Logout", command=self.logout, style="Ghost.TButton").pack(fill="x", padx=16, pady=(8,0))

        # NAVBAR: title + search + actions
        header = ttk.Frame(main, height=76, style="Header.TFrame")
        header.pack(fill="x", pady=(0,12))
        header.pack_propagate(False)

        left = ttk.Frame(header, style="Header.TFrame")
        left.pack(side="left", padx=10)
        ttk.Label(left, text="👟 SoleMate", style="Header.Title.TLabel").pack(anchor="w")
        ttk.Label(left, text="Professional Inventory Management System", style="Header.Sub.TLabel").pack(anchor="w")

        # search controls (center/right)
        self.search_var = tk.StringVar()
        self.search_var.set(SEARCH_PLACEHOLDER)
        search_frame = ttk.Frame(header, style="Header.TFrame")
        search_frame.pack(side="right", padx=(8,6), pady=12)
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, bg="white", fg="#111", insertbackground="#111", width=36, font=("Segoe UI", 10), relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
        search_entry.pack(side="left", padx=(0,4))
        def on_search_focus_in(e):
            if self.search_var.get() == SEARCH_PLACEHOLDER:
                search_entry.delete(0, tk.END)
        def on_search_focus_out(e):
            if not self.search_var.get().strip():
                self.search_var.set(SEARCH_PLACEHOLDER)
        search_entry.bind("<FocusIn>", on_search_focus_in)
        search_entry.bind("<FocusOut>", on_search_focus_out)
        search_entry.bind("<Return>", lambda e: self.on_search())
        ttk.Button(search_frame, text="Find", command=self.on_search, style="Accent.TButton").pack(side="left", padx=(0,4))
        ttk.Button(search_frame, text="Clear", command=self.on_clear_search).pack(side="left")

        # hidden category/supplier filters (exist so load_products can set values)
        self.category_var = tk.StringVar()
        self.supplier_var = tk.StringVar()
        self.category_filter = ttk.Combobox(header, textvariable=self.category_var, values=["All Categories"], width=18, state="readonly")
        self.category_filter.set("All Categories")
        self.supplier_filter = ttk.Combobox(header, textvariable=self.supplier_var, values=["All Suppliers"], width=18, state="readonly")
        self.supplier_filter.set("All Suppliers")

        right = ttk.Frame(header, style="Header.TFrame")
        right.pack(side="right", padx=12)
        ttk.Button(right, text="➕ Add Product", style="Primary.TButton", command=self.add_product).pack(side="right", padx=(6,0))
        ttk.Button(right, text="💰 Quick Sale", style="Ghost.TButton", command=self.open_quick_sale).pack(side="right", padx=(6,0))

        # KPI table instead of cards
        kpi_frame = ttk.Frame(main, padding=(6,6), style="Header.TFrame")
        kpi_frame.pack(fill="x", pady=(0,12))
        self.kpi_table = ttk.Treeview(kpi_frame, columns=("Metric","Value"), show="headings", height=4, style="Grid.Treeview")
        self.kpi_table.heading("Metric", text="Metric")
        self.kpi_table.heading("Value", text="Value")
        self.kpi_table.column("Metric", width=240, anchor="w")
        self.kpi_table.column("Value", width=140, anchor="center")
        self.kpi_table.pack(side="left", fill="x")
        kpi_sb = ttk.Scrollbar(kpi_frame, orient="vertical", command=self.kpi_table.yview)
        self.kpi_table.configure(yscrollcommand=kpi_sb.set)
        kpi_sb.pack(side="left", fill="y", padx=(6,0))

        # main content split and products tree (create here so tree exists)
        content = ttk.Frame(main, style="Header.TFrame"); content.pack(fill="both", expand=True)
        left_pane = ttk.Frame(content, style="Header.TFrame"); left_pane.pack(side="left", fill="both", expand=True, padx=(0,8))
        right_pane = ttk.Frame(content, style="Header.TFrame", width=360); right_pane.pack(side="right", fill="y")

        columns = ("ID","SKU","Name","Brand","Category","Supplier","Size","Cost","Price","MRP","Stock")
        self.tree = ttk.Treeview(left_pane, columns=columns, show="headings", style="Grid.Treeview")
        for col in columns:
            self.tree.heading(col, text=col)
            if col == "Name":
                self.tree.column(col, width=300, anchor="w")
            elif col in ("Cost","Price","MRP"):
                self.tree.column(col, width=90, anchor="e")
            elif col == "Stock":
                self.tree.column(col, width=80, anchor="center")
            else:
                self.tree.column(col, width=110, anchor="center")
        tree_sb = ttk.Scrollbar(left_pane, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_sb.set)
        self.tree.pack(fill="both", expand=True, side="left"); tree_sb.pack(side="right", fill="y")
        try:
            self.tree.tag_configure('oddrow', background=self.COLORS['row_odd'])
            self.tree.tag_configure('evenrow', background=self.COLORS['row_even'])
            self.tree.tag_configure('lowstock', background='#2a1f1f', foreground='#ff6b6b')
        except Exception:
            pass
        
        # Add right-click context menu
        self.context_menu = tk.Menu(self.root, tearoff=0, bg=self.COLORS['card'], fg=self.COLORS['text'],
                                    activebackground=self.COLORS['accent'], activeforeground='white')
        self.context_menu.add_command(label="📝 Edit Product", command=lambda: messagebox.showinfo("Edit", "Edit feature coming soon"))
        self.context_menu.add_command(label="🗑️ Delete Product", command=self.delete_selected_product)
        self.context_menu.add_command(label="💰 Create Sale", command=self.create_sale)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="📋 Copy Details", command=lambda: messagebox.showinfo("Copy", "Copy feature coming soon"))
        
        def show_context_menu(event):
            item = self.tree.identify_row(event.y)
            if item:
                self.tree.selection_set(item)
                self.context_menu.post(event.x_root, event.y_root)
        
        self.tree.bind("<Button-3>", show_context_menu)  # Right-click
        self.tree.bind("<Double-1>", lambda e: self.create_sale())  # Double-click to create sale

        # right panel tables
        orders_frame = ttk.Frame(right_pane, style="Card.TFrame", padding=8); orders_frame.pack(fill="both", expand=False, pady=(0,8))
        ttk.Label(orders_frame, text="Recent Orders", style="Card.Small.TLabel").pack(anchor="w")
        self.orders_preview = ttk.Treeview(orders_frame, columns=("Order No","Date","Customer","Total"), show='headings', height=7, style="Grid.Treeview")
        for c, w, a in (("Order No", 120, 'center'), ("Date", 140, 'center'), ("Customer", 180, 'w'), ("Total", 90, 'e')):
            self.orders_preview.heading(c, text=c)
            self.orders_preview.column(c, width=w, anchor=a)
        self.orders_preview.pack(side='left', fill='both', expand=True)
        orders_sb = ttk.Scrollbar(orders_frame, orient='vertical', command=self.orders_preview.yview)
        self.orders_preview.configure(yscrollcommand=orders_sb.set)
        orders_sb.pack(side='right', fill='y')

        low_frame = ttk.Frame(right_pane, style="Card.TFrame", padding=8); low_frame.pack(fill="both", expand=True)
        ttk.Label(low_frame, text="Low Stock Items", style="Card.Small.TLabel").pack(anchor="w")
        self.lowstock_preview = ttk.Treeview(low_frame, columns=("Name","Qty"), show='headings', height=8, style="Grid.Treeview")
        self.lowstock_preview.heading("Name", text="Name")
        self.lowstock_preview.heading("Qty", text="Qty")
        self.lowstock_preview.column("Name", width=220, anchor='w')
        self.lowstock_preview.column("Qty", width=60, anchor='center')
        self.lowstock_preview.pack(side='left', fill='both', expand=True)
        low_sb = ttk.Scrollbar(low_frame, orient='vertical', command=self.lowstock_preview.yview)
        self.lowstock_preview.configure(yscrollcommand=low_sb.set)
        low_sb.pack(side='right', fill='y')

        # footer / status
        status = ttk.Frame(main, height=28); status.pack(fill="x", pady=(8,0))
        user_text = f" | User: {current_user.get('username')}" if isinstance(current_user, dict) and current_user.get('username') else (f" | User: {current_user}" if current_user else "")
        self.status_label = ttk.Label(status, text="Ready" + user_text, foreground=self.COLORS['muted'], background=self.COLORS['bg'])
        self.status_label.pack(side="left")

        # cache and initial load
        self._image_cache = {}
        self.load_products()
        
        # Restore session state after UI is loaded
        self.root.after(100, self._restore_session)
        
        # Save session on window close
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Auto-save session periodically
        self._auto_save_session()

    def on_search(self):
        query = self.search_var.get().strip()
        # Remove placeholder text if present
        if query == SEARCH_PLACEHOLDER:
            query = ""
        if not query:
            self.load_products()
            return
        qlow = query.lower()
        all_rows = _fetch_products_from_db()
        filtered = []
        for r in all_rows:
            name = (r.get('name') or '').lower()
            sku = (r.get('sku') or '').lower()
            brand = (r.get('brand') or '').lower()
            category = (r.get('category') or '').lower()
            if qlow in name or qlow in sku or qlow in brand or qlow in category:
                filtered.append(r)
        self._populate_tree(filtered)
        self.status_label.config(text=f"🔍 {len(filtered)} result(s) found for '{query}'")

    def on_clear_search(self):
        self.search_var.set(SEARCH_PLACEHOLDER)
        self.load_products()
        self.status_label.config(text="Ready" + (f" | User: {self.username}" if self.username else ""))

    def load_products(self):
        rows = _fetch_products_from_db() or []
        # populate category/supplier filters with known values
        cats = sorted({(r.get('category') or '').strip() for r in rows if r.get('category')})
        sups = sorted({(r.get('supplier') or '').strip() for r in rows if r.get('supplier')})
        self.category_filter['values'] = ["All Categories"] + cats
        self.supplier_filter['values'] = ["All Suppliers"] + sups

        total_products = len(rows)
        total_stock = sum(int(r.get("quantity") or 0) for r in rows)
        low_stock_count = sum(1 for r in rows if int((r.get("quantity") or 0)) <= getattr(self, 'REORDER_THRESHOLD', 5))

        # populate KPI table
        for it in self.kpi_table.get_children():
            self.kpi_table.delete(it)
        self.kpi_table.insert("", "end", values=("Total Products", str(total_products)))
        self.kpi_table.insert("", "end", values=("Total Stock", str(total_stock)))
        self.kpi_table.insert("", "end", values=("Low Stock", f"{low_stock_count}"))
        # Sales KPIs
        try:
            summary = getattr(db, 'get_sales_summary', lambda: {})() or {}
        except Exception:
            summary = {}
        if summary:
            self.kpi_table.insert("", "end", values=("Total Earnings", f"{float(summary.get('total_revenue',0)):.2f}"))
            self.kpi_table.insert("", "end", values=("Total Orders", str(int(summary.get('total_orders',0)))))
            self.kpi_table.insert("", "end", values=("Total Items Sold", str(int(summary.get('total_items',0)))))
            self.kpi_table.insert("", "end", values=("Today Earnings", f"{float(summary.get('day_revenue',0)):.2f}"))
            self.kpi_table.insert("", "end", values=("This Month Earnings", f"{float(summary.get('month_revenue',0)):.2f}"))
            self.kpi_table.insert("", "end", values=("This Year Earnings", f"{float(summary.get('year_revenue',0)):.2f}"))
            self.kpi_table.insert("", "end", values=("Today Items Sold", str(int(summary.get('day_items',0)))))
            self.kpi_table.insert("", "end", values=("This Month Items Sold", str(int(summary.get('month_items',0)))))
            self.kpi_table.insert("", "end", values=("This Year Items Sold", str(int(summary.get('year_items',0)))))

        # populate recent orders table
        try:
            orders = _fetch_orders_from_db()[:10]
        except Exception:
            orders = []
        for it in self.orders_preview.get_children():
            self.orders_preview.delete(it)
        for o in orders:
            ono = o.get('order_no') or ''
            date = _format_date(o.get('date') or o.get('created_at') or '')
            cust = o.get('customer') or o.get('customer_name') or ''
            total = f"{float(o.get('total') or 0):.2f}"
            self.orders_preview.insert('', 'end', values=(ono, date, cust, total))

        # populate low stock table
        for it in self.lowstock_preview.get_children():
            self.lowstock_preview.delete(it)
        threshold = getattr(self, 'REORDER_THRESHOLD', 5)
        low_rows = [r for r in rows if int(r.get('quantity') or 0) <= threshold]
        # sort by quantity ascending
        low_rows.sort(key=lambda r: int(r.get('quantity') or 0))
        for r in low_rows[:10]:
            self.lowstock_preview.insert('', 'end', values=(r.get('name') or '', int(r.get('quantity') or 0)))
        self._populate_tree(rows)
        self.status_label.config(text=f"✅ Loaded {total_products} products | Stock: {total_stock} units | Low Stock: {low_stock_count}" + (f" | User: {self.username}" if self.username else ""))

    def _populate_tree(self, rows):
        for it in self.tree.get_children():
            self.tree.delete(it)
        self._image_cache.clear()
        reorder_threshold = getattr(self, 'REORDER_THRESHOLD', 5)
        for idx, r in enumerate(rows):
            pid = r.get("product_id") or r.get("id") or ''
            sku = r.get("sku") or ''
            name = r.get("name") or ''
            brand = r.get("brand") or ''
            category = r.get("category") or ''
            supplier = r.get("supplier") or ''
            size = r.get("size") or ''
            cost = r.get("cost")
            price = r.get("price")
            mrp = r.get("mrp")
            qty = r.get("quantity")
            cost_text = f"{float(cost):.2f}" if cost is not None else ""
            price_text = f"{float(price):.2f}" if price is not None else "0.00"
            mrp_text = f"{float(mrp):.2f}" if mrp is not None else ""
            qty_text = str(int(qty)) if qty is not None else "0"
            vals = (pid, sku, name, brand, category, supplier, size, cost_text, price_text, mrp_text, qty_text)
            tag = 'lowstock' if int((qty or 0)) <= reorder_threshold else ('evenrow' if idx % 2 else 'oddrow')
            self.tree.insert("", "end", values=vals, tags=(tag,))

    def add_product(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Add Product - SoleMate")
        dlg.configure(bg="#1a1a2e")
        # Make fullscreen
        try:
            dlg.state('zoomed')
        except:
            pass
        try:
            dlg.attributes('-zoomed', True)
        except:
            pass
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.update_idletasks()
        
        # Main container
        main_container = tk.Frame(dlg, bg="#1a1a2e")
        main_container.pack(fill="both", expand=True, padx=50, pady=50)
        
        # Top section - Choose Image button centered
        top_frame = tk.Frame(main_container, bg="#1a1a2e")
        top_frame.pack(fill="x", pady=(0, 30))
        
        preview_path = {"p": None}
        preview_lbl = None
        
        def choose_image():
            if not PIL_AVAILABLE:
                messagebox.showerror(
                    "Missing dependency",
                    "Pillow (PIL) is not installed. Install it with:\n\n    pip install Pillow\n\nImage features will be disabled until Pillow is installed."
                )
                return
            fp = filedialog.askopenfilename(filetypes=[("Images","*.png;*.jpg;*.jpeg;*.gif;*.bmp")])
            if not fp:
                return
            try:
                img = Image.open(fp)
                img.thumbnail((150, 150))
                photo = ImageTk.PhotoImage(img)
                if preview_lbl:
                    preview_lbl.configure(image=photo, text="", bg="#1a1a2e")
                    preview_lbl.image = photo
                preview_path["p"] = fp
            except Exception as e:
                messagebox.showwarning("Image", f"Failed to open image: {e}")
        
        choose_img_btn = tk.Button(top_frame, text="Choose Image", 
                                  command=choose_image,
                                  bg="#21a1f1", fg="white",
                                  font=("Segoe UI", 10, "bold"),
                                  relief="flat", padx=20, pady=8,
                                  cursor="hand2")
        choose_img_btn.pack(anchor="center")
        choose_img_btn.bind("<Enter>", lambda e: choose_img_btn.config(bg="#0f7fb0"))
        choose_img_btn.bind("<Leave>", lambda e: choose_img_btn.config(bg="#21a1f1"))
        
        # Image preview label (will be updated when image is chosen)
        preview_lbl = tk.Label(top_frame, text="", bg="#1a1a2e")
        preview_lbl.pack(anchor="center", pady=(10, 0))
        
        # Form container with horizontal layout (label left, input right)
        form_frame = tk.Frame(main_container, bg="#1a1a2e")
        form_frame.pack(fill="both", expand=True, pady=(0, 20))
        
        # Form fields - horizontal layout (label on left, input on right)
        fields = {}
        field_list = [
            ("SKU", "sku", ""),
            ("Name", "name", ""),
            ("Brand", "brand", ""),
            ("Category", "category", ""),
            ("Supplier", "supplier", ""),
            ("Barcode", "barcode", ""),
            ("Size", "size", ""),
            ("Cost", "cost", "0"),
            ("Price", "price", "0"),
            ("MRP", "mrp", "0"),
            ("Initial Qty", "qty", "0"),
        ]
        
        for label, key, defval in field_list:
            # Row frame for label and input
            row_frame = tk.Frame(form_frame, bg="#1a1a2e")
            row_frame.pack(fill="x", pady=8, padx=50)
            
            # Label on left
            lbl = tk.Label(row_frame, text=label + ":", 
                          font=("Segoe UI", 10),
                          bg="#1a1a2e", fg="white",
                          anchor="w", width=15)
            lbl.pack(side="left", padx=(0, 15))
            
            # Entry field on right
            ent = tk.Entry(row_frame, 
                          bg="white", fg="#111", 
                          insertbackground="#111",
                          font=("Segoe UI", 10),
                          relief="flat",
                          highlightthickness=1, 
                          highlightbackground="#666",
                          highlightcolor="#21a1f1",
                          width=40)
            ent.pack(side="left", fill="x", expand=True, padx=(0, 0), pady=2)
            ent.insert(0, defval)
            fields[key] = ent
        
        # Force update to ensure all fields are visible
        form_frame.update_idletasks()
        
        # Button section - stacked vertically at bottom right
        button_frame = tk.Frame(main_container, bg="#1a1a2e")
        button_frame.pack(fill="x", pady=(20, 0))
        
        # Right-aligned container for buttons
        button_right_frame = tk.Frame(button_frame, bg="#1a1a2e")
        button_right_frame.pack(side="right")
        
        def on_save():
            sku = fields["sku"].get().strip()
            name = fields["name"].get().strip()
            brand = fields["brand"].get().strip()
            category = fields["category"].get().strip()
            supplier = fields["supplier"].get().strip()
            barcode = fields["barcode"].get().strip()
            size = fields["size"].get().strip()
            try:
                cost = float(fields["cost"].get().strip() or "0")
                price = float(fields["price"].get().strip() or "0")
                mrp = float(fields["mrp"].get().strip() or price)
                qty = int(fields["qty"].get().strip() or "0")
            except Exception:
                messagebox.showwarning("Invalid", "Price/Cost/Qty invalid"); return
            img_fname = None
            if preview_path["p"]:
                src = preview_path["p"]; base = os.path.basename(src)
                dest = os.path.join(self.images_dir, f"{sku or 'img'}_{base}")
                try:
                    shutil.copy2(src, dest); img_fname = os.path.basename(dest)
                except Exception as e:
                    messagebox.showwarning("Image", f"Could not save image: {e}")
            add_fn = getattr(db, "add_product", None)
            if not add_fn:
                messagebox.showerror("DB", "add_product not found"); dlg.destroy(); return
            try:
                # try accepting extra fields: category, supplier, barcode, cost, mrp, image_path
                try:
                    add_fn(sku, name, brand, size, "", price, mrp, initial_qty=qty,
                           category=category, supplier=supplier, barcode=barcode, cost=cost, image_path=img_fname)
                except TypeError:
                    try:
                        add_fn(sku, name, brand, size, "", price, mrp, initial_qty=qty, image_path=img_fname)
                    except TypeError:
                        add_fn(sku, name, brand, size, "", price, mrp, qty)
                messagebox.showinfo("Success", "✅ Product added successfully!")
                dlg.destroy(); self.load_products()
            except Exception as e:
                messagebox.showerror("DB Error", str(e))
        
        save_btn = tk.Button(button_right_frame, text="Save", 
                            command=on_save,
                            bg="#21a1f1", fg="white",
                            font=("Segoe UI", 10, "bold"),
                            relief="flat", padx=30, pady=10,
                            cursor="hand2", width=15)
        save_btn.pack(pady=(0, 10))
        save_btn.bind("<Enter>", lambda e: save_btn.config(bg="#0f7fb0"))
        save_btn.bind("<Leave>", lambda e: save_btn.config(bg="#21a1f1"))
        
        cancel_btn = tk.Button(button_right_frame, text="Cancel", 
                              command=dlg.destroy,
                              bg="white", fg="#1a1a2e",
                              font=("Segoe UI", 10, "bold"),
                              relief="solid", bd=2,
                              highlightthickness=0,
                              padx=30, pady=10,
                              cursor="hand2", width=15)
        cancel_btn.pack()
        cancel_btn.bind("<Enter>", lambda e: cancel_btn.config(bg="#f0f0f0"))
        cancel_btn.bind("<Leave>", lambda e: cancel_btn.config(bg="white"))
        
        # Force update to ensure all fields are visible
        dlg.update_idletasks()

# ---------- NEW: open_quick_sale and helper lookup ----------
    def open_quick_sale(self):
        # lookup function tries multiple db helpers by sku or barcode
        def lookup(code):
            # try barcode lookup
            if hasattr(db, 'get_product_by_barcode'):
                res = db.get_product_by_barcode(code)
                if res: return res
            # try sku lookup
            if hasattr(db, 'get_product_by_sku'):
                res = db.get_product_by_sku(code)
                if res: return res
            # fallback: search through products
            products = _fetch_products_from_db()
            for p in products:
                if (p.get('sku') or "") == code or (p.get('barcode') or "") == code:
                    return p
            return None

        dlg = QuickSaleDialog(self.root, lookup)
        self.root.wait_window(dlg)
        result = getattr(dlg, 'result', None)
        if not result:
            return
        prod = result['product']
        qty = result['qty']
        create_fn = getattr(db, 'create_order', None)
        if not create_fn:
            messagebox.showerror("DB", "create_order not found")
            return
        order_no = 'ORD' + datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        items = [{'product_id': prod.get('product_id') or prod.get('id'), 'quantity': qty, 'unit_price': float(prod.get('price') or 0)}]
        try:
            create_fn(order_no, 1, 1, items)
            messagebox.showinfo("Sold", f"Order {order_no} created")
            self.load_products()
        except Exception as e:
            messagebox.showerror("DB Error", str(e))

    def create_sale(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a product"); return
        item = self.tree.item(sel[0])["values"]
        try:
            pid = item[0]; name = item[2]; stock = int(item[10]);
            # Prefer Price, then MRP, then Cost
            unit_price = float(item[8] or item[9] or item[7] or 0)
        except Exception:
            messagebox.showerror("Data", "Invalid row data"); return
        if stock <= 0:
            messagebox.showwarning("Stock", "Out of stock"); return
        dlg = tk.Toplevel(self.root); dlg.title("Create Sale")
        # Make fullscreen
        try:
            dlg.state('zoomed')
        except:
            pass
        try:
            dlg.attributes('-zoomed', True)
        except:
            pass
        dlg.transient(self.root); dlg.grab_set()
        dlg.update_idletasks()
        frm = ttk.Frame(dlg, padding=10); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"{name}").pack(); ttk.Label(frm, text=f"Available: {stock}").pack()
        ttk.Label(frm, text="Quantity:").pack(anchor="w")
        q_ent = tk.Entry(frm, bg="white", fg="#111", insertbackground="#111", font=("Segoe UI", 10), relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
        q_ent.pack(fill="x", pady=(4,0)); q_ent.insert(0,"1")
        def on_create():
            try:
                q = int(q_ent.get().strip())
            except Exception:
                messagebox.showwarning("Invalid","Quantity must be integer"); return
            if q <=0 or q > stock:
                messagebox.showwarning("Invalid","Quantity out of range"); return
            create_fn = getattr(db, "create_order", None)
            if not create_fn:
                messagebox.showerror("DB","create_order not found"); dlg.destroy(); return
            order_no = "ORD" + datetime.datetime.now().strftime("%Y%m%d%H%M%S")
            items = [{"product_id": pid, "quantity": q, "unit_price": unit_price}]
            try:
                create_fn(order_no, 1, 1, items)
                messagebox.showinfo("Created", f"Order {order_no} created")
                dlg.destroy(); self.load_products()
            except Exception as e:
                messagebox.showerror("DB Error", str(e))
        ttk.Button(frm, text="Create Sale", command=on_create, style="Accent.TButton").pack(pady=8)
        ttk.Button(frm, text="Cancel", command=dlg.destroy).pack()

    def delete_selected_product(self):
        """Delete selected product (soft delete)."""
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a product to delete")
            return
        item = self.tree.item(sel[0])["values"]
        try:
            pid = item[0]
            name = item[2]
        except Exception:
            messagebox.showerror("Data", "Invalid row data")
            return
        
        if not messagebox.askyesno("Confirm Delete", f"Delete product '{name}'?\n\nNote: This will hide it from view, but you can restore it later."):
            return
        
        try:
            if hasattr(db, 'delete_product'):
                db.delete_product(pid)
                messagebox.showinfo("Deleted", f"Product '{name}' has been deleted.\nYou can restore it from the 'Restore Deleted' menu.")
                self.load_products()
            else:
                messagebox.showerror("DB", "delete_product function not available")
        except Exception as e:
            messagebox.showerror("DB Error", str(e))

    def delete_all_products(self):
        """Delete all products - shows dialog with soft delete and permanent delete options."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Delete All Products")
        # Make fullscreen
        try:
            dlg.state('zoomed')
        except:
            pass
        try:
            dlg.attributes('-zoomed', True)
        except:
            pass
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.update_idletasks()
        
        frm = ttk.Frame(dlg, padding=20)
        frm.pack(fill="both", expand=True)
        
        ttk.Label(frm, text="⚠️ Delete All Products", font=("Segoe UI", 14, "bold")).pack(pady=(0, 10))
        ttk.Label(frm, text="Choose how you want to delete all products:", font=("Segoe UI", 10)).pack(pady=(0, 20))
        
        # Soft delete option
        soft_frame = ttk.Frame(frm)
        soft_frame.pack(fill="x", pady=(0, 15))
        ttk.Label(soft_frame, text="🗑️ Soft Delete (Recommended)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(soft_frame, text="Products will be hidden but can be restored later.", 
                 font=("Segoe UI", 9), foreground=self.COLORS['muted']).pack(anchor="w", pady=(2, 0))
        
        def soft_delete():
            dlg.destroy()
            if not messagebox.askyesno("Confirm Soft Delete", "Soft delete ALL products?\n\nProducts will be hidden but can be restored later."):
                return
            try:
                if hasattr(db, 'delete_all_products'):
                    db.delete_all_products()
                    messagebox.showinfo("Deleted", "All products have been soft deleted.\nYou can restore them from the 'Restore Deleted' menu.")
                    self.load_products()
                else:
                    messagebox.showerror("DB", "delete_all_products not available")
            except Exception as e:
                messagebox.showerror("DB Error", str(e))
        
        ttk.Button(soft_frame, text="Soft Delete All", command=soft_delete, 
                  style="Accent.TButton").pack(anchor="w", pady=(8, 0))
        
        # Permanent delete option
        perm_frame = ttk.Frame(frm)
        perm_frame.pack(fill="x", pady=(0, 15))
        ttk.Label(perm_frame, text="💀 Permanent Delete (Dangerous!)", 
                 font=("Segoe UI", 10, "bold"), foreground="#ff4444").pack(anchor="w")
        ttk.Label(perm_frame, text="Products will be permanently removed from database. This CANNOT be undone!", 
                 font=("Segoe UI", 9), foreground="#ff6666").pack(anchor="w", pady=(2, 0))
        
        def permanent_delete():
            dlg.destroy()
            # Double confirmation for permanent delete
            if not messagebox.askyesno("⚠️ WARNING: Permanent Delete", 
                "Are you ABSOLUTELY SURE you want to PERMANENTLY delete ALL products?\n\n"
                "This action CANNOT be undone!\n"
                "All product data will be lost forever.\n\n"
                "Type 'DELETE' to confirm (case sensitive):"):
                return
            
            # Triple confirmation with text input
            confirm_dlg = tk.Toplevel(self.root)
            confirm_dlg.title("Final Confirmation")
            confirm_dlg.geometry("450x200")
            confirm_dlg.transient(self.root)
            confirm_dlg.grab_set()
            
            confirm_frm = ttk.Frame(confirm_dlg, padding=20)
            confirm_frm.pack(fill="both", expand=True)
            
            ttk.Label(confirm_frm, text="⚠️ FINAL WARNING", font=("Segoe UI", 12, "bold"), 
                     foreground="#ff0000").pack(pady=(0, 10))
            ttk.Label(confirm_frm, text="Type 'PERMANENT DELETE' to confirm:", 
                     font=("Segoe UI", 10)).pack(pady=(0, 10))
            
            confirm_entry = tk.Entry(confirm_frm, bg="white", fg="#111", insertbackground="#111", font=("Segoe UI", 10), width=30, relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
            confirm_entry.pack(pady=(0, 15))
            confirm_entry.focus_set()
            
            def do_permanent_delete():
                if confirm_entry.get() != "PERMANENT DELETE":
                    messagebox.showerror("Invalid", "Confirmation text does not match!", parent=confirm_dlg)
                    return
                
                confirm_dlg.destroy()
                try:
                    if hasattr(db, 'permanently_delete_all_products'):
                        db.permanently_delete_all_products()
                        messagebox.showinfo("Deleted", "All products have been PERMANENTLY deleted.\nThis action cannot be undone.")
                        self.load_products()
                    else:
                        messagebox.showerror("DB", "permanently_delete_all_products function not available")
                except Exception as e:
                    messagebox.showerror("DB Error", str(e))
            
            btn_frame = ttk.Frame(confirm_frm)
            btn_frame.pack(fill="x")
            ttk.Button(btn_frame, text="Cancel", command=confirm_dlg.destroy).pack(side="right", padx=(5, 0))
            ttk.Button(btn_frame, text="⚠️ Delete Permanently", command=do_permanent_delete, 
                      style="Accent.TButton").pack(side="right")
            
            confirm_entry.bind("<Return>", lambda e: do_permanent_delete())
        
        ttk.Button(perm_frame, text="⚠️ Permanent Delete All", command=permanent_delete, 
                  style="Accent.TButton").pack(anchor="w", pady=(8, 0))
        
        ttk.Button(frm, text="Cancel", command=dlg.destroy).pack(pady=(10, 0))
    
    def show_restore_dialog(self):
        """Show dialog to restore deleted products."""
        try:
            deleted_products = db.get_deleted_products() if hasattr(db, 'get_deleted_products') else []
        except Exception:
            deleted_products = []
        
        if not deleted_products:
            messagebox.showinfo("No Deleted Items", "No deleted products to restore.")
            return
        
        win = tk.Toplevel(self.root)
        win.title("Restore Deleted Products")
        # Make dialog fullscreen/maximized too
        try:
            win.state('zoomed')
        except:
            pass
        try:
            win.attributes('-zoomed', True)
        except:
            pass
        win.transient(self.root)
        win.update_idletasks()
        
        # Main container with explicit background
        main_container = tk.Frame(win, bg='#071021')
        main_container.pack(fill="both", expand=True, padx=15, pady=15)
        
        # Header
        header_frame = tk.Frame(main_container, bg='#071021')
        header_frame.pack(fill="x", pady=(0, 15))
        header_label = tk.Label(header_frame, text=f"Found {len(deleted_products)} deleted product(s)", 
                 font=("Segoe UI", 14, "bold"), bg='#071021', fg='#e6eef6')
        header_label.pack(anchor="w")
        
        # Container for tree and scrollbar - with fixed height
        tree_container = tk.Frame(main_container, bg='#071021')
        tree_container.pack(fill="both", expand=True, pady=(0, 20))
        
        cols = ('ID', 'SKU', 'Name', 'Brand', 'Deleted At')
        tree = ttk.Treeview(tree_container, columns=cols, show='headings', height=18)
        for c in cols:
            tree.heading(c, text=c)
            if c == 'Name':
                tree.column(c, width=250, anchor='w')
            elif c == 'Deleted At':
                tree.column(c, width=180, anchor='center')
            else:
                tree.column(c, width=100, anchor='center')
        
        sb = ttk.Scrollbar(tree_container, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        
        for p in deleted_products:
            deleted_at = p.get('deleted_at', '')[:19] if p.get('deleted_at') else 'Unknown'
            tree.insert('', 'end', values=(
                p.get('id'),
                p.get('sku', ''),
                p.get('name', ''),
                p.get('brand', ''),
                deleted_at
            ))
        
        def restore_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Select", "Please select product(s) to restore")
                return
            restored = 0
            for item_id in sel:
                vals = tree.item(item_id)['values']
                pid = vals[0]
                try:
                    if hasattr(db, 'restore_product'):
                        db.restore_product(pid)
                        restored += 1
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to restore product: {e}")
                    return
            messagebox.showinfo("Restored", f"{restored} product(s) restored successfully")
            win.destroy()
            self.load_products()
        
        def restore_all():
            if not messagebox.askyesno("Confirm", f"Restore all {len(deleted_products)} deleted products?"):
                return
            try:
                if hasattr(db, 'restore_all_products'):
                    db.restore_all_products()
                    messagebox.showinfo("Restored", "All products restored successfully")
                    win.destroy()
                    self.load_products()
                else:
                    messagebox.showerror("DB", "restore_all_products not available")
            except Exception as e:
                messagebox.showerror("DB Error", str(e))
        
        def delete_permanently_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Select", "Please select product(s) to delete permanently")
                return
            
            # Get product names for confirmation
            product_names = []
            pids = []
            for item_id in sel:
                vals = tree.item(item_id)['values']
                pids.append(vals[0])
                product_names.append(vals[2])  # Name is at index 2
            
            # Warning confirmation
            names_text = "\n".join(product_names[:5])  # Show first 5 names
            if len(product_names) > 5:
                names_text += f"\n... and {len(product_names) - 5} more"
            
            if not messagebox.askyesno("⚠️ WARNING: Permanent Delete", 
                f"Are you ABSOLUTELY SURE you want to PERMANENTLY delete {len(pids)} product(s)?\n\n"
                f"This action CANNOT be undone!\n"
                f"Selected products:\n{names_text}\n\n"
                f"All data will be lost forever."):
                return
            
            # Final confirmation
            confirm_dlg = tk.Toplevel(win)
            confirm_dlg.title("Final Confirmation")
            confirm_dlg.geometry("450x180")
            confirm_dlg.transient(win)
            confirm_dlg.grab_set()
            
            confirm_frm = ttk.Frame(confirm_dlg, padding=20)
            confirm_frm.pack(fill="both", expand=True)
            
            ttk.Label(confirm_frm, text="⚠️ FINAL WARNING", font=("Segoe UI", 12, "bold"), 
                     foreground="#ff0000").pack(pady=(0, 10))
            ttk.Label(confirm_frm, text=f"Type 'DELETE' to permanently delete {len(pids)} product(s):", 
                     font=("Segoe UI", 10)).pack(pady=(0, 10))
            
            confirm_entry = tk.Entry(confirm_frm, bg="white", fg="#111", insertbackground="#111", 
                                    font=("Segoe UI", 10), width=30, relief="flat", 
                                    highlightthickness=1, highlightbackground="#d6dbe3")
            confirm_entry.pack(pady=(0, 15))
            confirm_entry.focus_set()
            
            def do_permanent_delete():
                if confirm_entry.get() != "DELETE":
                    messagebox.showerror("Invalid", "Confirmation text does not match!", parent=confirm_dlg)
                    return
                
                confirm_dlg.destroy()
                deleted = 0
                for pid in pids:
                    try:
                        if hasattr(db, 'permanently_delete_product'):
                            db.permanently_delete_product(pid)
                            deleted += 1
                        else:
                            messagebox.showerror("DB", "permanently_delete_product function not available")
                            return
                    except Exception as e:
                        messagebox.showerror("Error", f"Failed to delete product: {e}")
                        return
                
                messagebox.showinfo("Deleted", f"{deleted} product(s) permanently deleted.\nThis action cannot be undone.")
                win.destroy()
                self.load_products()
            
            btn_frame_confirm = ttk.Frame(confirm_frm)
            btn_frame_confirm.pack(fill="x")
            ttk.Button(btn_frame_confirm, text="Cancel", command=confirm_dlg.destroy).pack(side="right", padx=(5, 0))
            ttk.Button(btn_frame_confirm, text="⚠️ Delete Permanently", command=do_permanent_delete, 
                      style="Accent.TButton").pack(side="right")
            
            confirm_entry.bind("<Return>", lambda e: do_permanent_delete())
        
        # Bottom button frame - buttons at left and right (FIXED POSITION AT BOTTOM)
        bottom_btn_frame = tk.Frame(main_container, bg='#071021', height=80)
        bottom_btn_frame.pack(fill="x", side="bottom", pady=(20, 0))
        bottom_btn_frame.pack_propagate(False)
        
        # Left side button - Restore (BIG AND VISIBLE)
        restore_btn = tk.Button(bottom_btn_frame, text="♻️ RESTORE DATA", 
                               command=restore_selected, 
                               bg="#21a1f1", fg="white", 
                               font=("Segoe UI", 12, "bold"),
                               relief="raised", bd=3,
                               padx=30, pady=15,
                               cursor="hand2", width=25,
                               activebackground="#0f7fb0", activeforeground="white")
        restore_btn.pack(side="left", padx=(0, 30))
        
        # Right side button - Delete Permanently (BIG AND VISIBLE)
        delete_btn = tk.Button(bottom_btn_frame, text="💀 DELETE PERMANENTLY", 
                              command=delete_permanently_selected,
                              bg="#ff4444", fg="white",
                              font=("Segoe UI", 12, "bold"),
                              relief="raised", bd=3,
                              padx=30, pady=15,
                              cursor="hand2", width=25,
                              activebackground="#cc0000", activeforeground="white")
        delete_btn.pack(side="right")
        
        # Close button at very bottom center
        close_frame = tk.Frame(main_container, bg='#071021')
        close_frame.pack(fill="x", pady=(15, 0))
        close_btn = tk.Button(close_frame, text="✕ Close", command=win.destroy,
                             bg="#555", fg="white",
                             font=("Segoe UI", 10),
                             relief="flat", padx=20, pady=8,
                             cursor="hand2", width=15)
        close_btn.pack()
    
    def _restore_session(self):
        """Restore session state from database."""
        if not self.username:
            return
        try:
            session = db.get_session(self.username) if hasattr(db, 'get_session') else None
            if session:
                # Restore window geometry (but prefer maximized if it was maximized)
                if session.get('window_geometry'):
                    try:
                        # Check if geometry suggests maximized state
                        geom = session['window_geometry']
                        # If geometry is very large, assume it was maximized
                        if 'x' in geom:
                            parts = geom.split('x')
                            if len(parts) == 2:
                                width = parts[0]
                                height_part = parts[1].split('+')[0] if '+' in parts[1] else parts[1]
                                try:
                                    if int(width) > 1500 or int(height_part) > 1000:
                                        self.root.state('zoomed')
                                    else:
                                        self.root.geometry(geom)
                                except:
                                    self.root.state('zoomed')
                        else:
                            self.root.geometry(geom)
                    except Exception:
                        # Default to maximized if restore fails
                        self.root.state('zoomed')
                # Restore search query (after a small delay to ensure UI is ready)
                if session.get('search_query') and session['search_query'] != "🔍 Search products...":
                    def restore_search():
                        self.search_var.set(session['search_query'])
                        self.on_search()
                    self.root.after(200, restore_search)
                # Restore selected product (after products are loaded)
                if session.get('selected_product_id'):
                    def restore_selection():
                        selected_id = session['selected_product_id']
                        for item in self.tree.get_children():
                            vals = self.tree.item(item)['values']
                            if vals and vals[0] == selected_id:
                                self.tree.selection_set(item)
                                self.tree.see(item)
                                break
                    self.root.after(300, restore_selection)
        except Exception:
            pass  # Silently fail if session restore fails
    
    def _save_session(self):
        """Save current session state to database."""
        if not self.username:
            return
        try:
            geometry = self.root.geometry()
            search_query = self.search_var.get()
            selected_id = None
            sel = self.tree.selection()
            if sel:
                vals = self.tree.item(sel[0])['values']
                if vals:
                    selected_id = vals[0]
            
            if hasattr(db, 'save_session'):
                db.save_session(
                    username=self.username,
                    window_geometry=geometry,
                    last_view="products",
                    search_query=search_query,
                    selected_product_id=selected_id
                )
        except Exception:
            pass  # Silently fail if session save fails
    
    def _auto_save_session(self):
        """Auto-save session every 30 seconds."""
        self._save_session()
        self.root.after(30000, self._auto_save_session)
    
    def on_closing(self):
        """Handle window close event."""
        self._save_session()
        self.root.destroy()
    
    def logout(self):
        """Logout and return to login screen."""
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            self._save_session()
            self.root.destroy()
            # Restart application
            import subprocess
            import sys
            subprocess.Popen([sys.executable, __file__])
            sys.exit(0)

    def show_orders(self):
        """Open Orders window and populate from DB (defensive: works if db provides order functions)."""
        win = tk.Toplevel(self.root)
        win.title("Orders")
        # Make fullscreen
        try:
            win.state('zoomed')
        except:
            pass
        try:
            win.attributes('-zoomed', True)
        except:
            pass
        win.update_idletasks()
        frm = ttk.Frame(win, padding=10)
        frm.pack(fill="both", expand=True)

        cols = ('ID','Order No','Date','Customer','Total','Status')
        tree = ttk.Treeview(frm, columns=cols, show='headings', height=18)
        for c in cols:
            tree.heading(c, text=c)
            if c == 'Customer':
                tree.column(c, width=260, anchor='w')
            elif c == 'Order No':
                tree.column(c, width=140, anchor='center')
            elif c == 'Date':
                tree.column(c, width=160, anchor='center')
            elif c == 'Total':
                tree.column(c, width=100, anchor='e')
            else:
                tree.column(c, width=90, anchor='center')

        sb = ttk.Scrollbar(frm, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side='left', fill='both', expand=True)
        sb.pack(side ='right', fill='y')

        rows = _fetch_orders_from_db()
        if not rows:
            ttk.Label(frm, text="No orders found or DB function not available.", foreground='gray').pack(anchor='center', pady=8)
        else:
            for r in rows:
                # Debug: Print what we're getting (can remove later)
                # print("Order row:", r)
                
                # Get values with proper fallbacks - check all possible keys
                oid = r.get('id') or r.get('order_id') or ''
                ono = r.get('order_no') or r.get('order_number') or ''
                
                # Try multiple date field names
                date_val = r.get('created_at') or r.get('date') or r.get('order_date') or ''
                if date_val:
                    date = _format_date(date_val)
                else:
                    date = ''
                
                # Try multiple customer field names
                cust = r.get('customer_name') or r.get('customer') or r.get('customer_id') or ''
                
                total = r.get('total') or r.get('amount') or 0
                status = r.get('status') or 'Created'
                
                # Ensure all values are strings and not None
                oid_str = str(oid) if oid is not None else ''
                ono_str = str(ono) if ono is not None else ''
                date_str = str(date) if date else ''
                cust_str = str(cust) if cust is not None else ''
                total_str = f"{float(total):.2f}" if total else "0.00"
                status_str = str(status) if status else 'Created'
                
                # Insert with all values
                tree.insert('', 'end', values=(oid_str, ono_str, date_str, cust_str, total_str, status_str))

        def on_double(e):
            sel = tree.selection()
            if not sel:
                return
            vals = tree.item(sel[0])['values']
            oid, ono, date, cust, total, status = vals
            msg = f"Order: {ono}\nDate: {date}\nCustomer: {cust}\nTotal: {total}\nStatus: {status}"
            messagebox.showinfo("Order Details", msg, parent=win)

        tree.bind("<Double-1>", on_double)
    
    def show_customers(self):
        """Show customers management window."""
        win = tk.Toplevel(self.root)
        win.title("Customers Management")
        # Make fullscreen
        try:
            win.state('zoomed')
        except:
            pass
        try:
            win.attributes('-zoomed', True)
        except:
            pass
        win.update_idletasks()
        
        main_frame = ttk.Frame(win, padding=15)
        main_frame.pack(fill="both", expand=True)
        
        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill="x", pady=(0, 15))
        ttk.Label(header_frame, text="Customers Management", 
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        
        btn_frame = ttk.Frame(header_frame)
        btn_frame.pack(side="right")
        ttk.Button(btn_frame, text="Add Customer", command=lambda: self.add_customer_dialog(win), 
                  style="Accent.TButton").pack(side="left", padx=(0, 8))
        
        # Search frame
        search_frame = ttk.Frame(main_frame)
        search_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(search_frame, text="Search:").pack(side="left", padx=(0, 5))
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=search_var, bg="white", fg="#111", 
                               font=("Segoe UI", 10), width=30, relief="flat", 
                               highlightthickness=1, highlightbackground="#d6dbe3")
        search_entry.pack(side="left", padx=(0, 10))
        
        # Table
        cols = ('ID', 'Name', 'Email', 'Phone', 'City', 'Total Orders', 'Total Spent', 'Last Order')
        tree = ttk.Treeview(main_frame, columns=cols, show='headings', height=20, style="Grid.Treeview")
        for c in cols:
            tree.heading(c, text=c)
            if c == 'Name':
                tree.column(c, width=200, anchor='w')
            elif c == 'Email':
                tree.column(c, width=200, anchor='w')
            elif c == 'Phone':
                tree.column(c, width=120, anchor='center')
            elif c == 'Total Spent':
                tree.column(c, width=120, anchor='e')
            elif c == 'Last Order':
                tree.column(c, width=150, anchor='center')
            else:
                tree.column(c, width=100, anchor='center')
        
        sb = ttk.Scrollbar(main_frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        
        # Populate table
        def refresh_table():
            for item in tree.get_children():
                tree.delete(item)
            try:
                customers = db.get_customers() if hasattr(db, 'get_customers') else []
                for c in customers:
                    self._insert_customer_row(tree, c)
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load customers: {e}", parent=win)
        
        def on_search():
            query = search_var.get().strip().lower()
            for item in tree.get_children():
                tree.delete(item)
            try:
                customers = db.get_customers() if hasattr(db, 'get_customers') else []
                for c in customers:
                    if not query or query in (c.get('name') or '').lower() or query in (c.get('email') or '').lower() or query in (c.get('phone') or '').lower():
                        self._insert_customer_row(tree, c)
            except Exception as e:
                messagebox.showerror("Error", f"Failed to search: {e}", parent=win)
        
        search_entry.bind("<KeyRelease>", lambda e: on_search())
        ttk.Button(search_frame, text="Refresh", command=refresh_table).pack(side="left", padx=(0, 5))
        ttk.Button(search_frame, text="Clear", command=lambda: [search_var.set(''), on_search()]).pack(side="left")
        
        self.refresh_customers_table = refresh_table
        refresh_table()
        
        # Right-click menu
        context_menu = tk.Menu(win, tearoff=0, bg=self.COLORS['card'], fg=self.COLORS['text'],
                              activebackground=self.COLORS['accent'], activeforeground='white')
        context_menu.add_command(label="Edit Customer", command=lambda: self.edit_customer_dialog(win, tree))
        context_menu.add_command(label="View Orders", command=lambda: self.view_customer_orders(win, tree))
        context_menu.add_separator()
        context_menu.add_command(label="Delete Customer", command=lambda: self.delete_customer_action(win, tree))
        
        def show_context_menu(event):
            item = tree.identify_row(event.y)
            if item:
                tree.selection_set(item)
                context_menu.post(event.x_root, event.y_root)
        
        tree.bind("<Button-3>", show_context_menu)
        tree.bind("<Double-1>", lambda e: self.view_customer_orders(win, tree))
    
    def _insert_customer_row(self, tree, customer):
        """Insert a customer row into the tree."""
        cid = customer.get('id') or ''
        name = customer.get('name') or ''
        email = customer.get('email') or ''
        phone = customer.get('phone') or ''
        city = customer.get('city') or ''
        order_count = customer.get('order_count') or customer.get('total_orders') or 0
        total_spent = customer.get('total_spent') or 0
        last_order = customer.get('last_order_date') or ''
        if last_order:
            try:
                last_order = last_order[:19].replace('T', ' ')
            except:
                pass
        
        tree.insert('', 'end', values=(
            str(cid), name, email, phone, city, 
            str(order_count), f"${float(total_spent):.2f}", last_order
        ))
    
    def add_customer_dialog(self, parent):
        """Dialog to add a new customer."""
        dlg = tk.Toplevel(parent)
        dlg.title("Add Customer")
        try:
            dlg.state('zoomed')
        except:
            pass
        dlg.transient(parent)
        dlg.grab_set()
        
        frm = ttk.Frame(dlg, padding=20)
        frm.pack(fill="both", expand=True)
        
        fields = {}
        for label, key in [("Name *", "name"), ("Email", "email"), ("Phone", "phone"), 
                          ("Address", "address"), ("City", "city")]:
            ttk.Label(frm, text=label+":").pack(anchor="w", pady=(10, 0))
            ent = tk.Entry(frm, bg="white", fg="#111", font=("Segoe UI", 10), width=40,
                          relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
            ent.pack(fill="x", pady=(5, 0))
            fields[key] = ent
        
        def on_save():
            name = fields['name'].get().strip()
            if not name:
                messagebox.showwarning("Required", "Name is required!", parent=dlg)
                return
            
            try:
                if hasattr(db, 'add_customer'):
                    db.add_customer(
                        name=name,
                        email=fields['email'].get().strip() or None,
                        phone=fields['phone'].get().strip() or None,
                        address=fields['address'].get().strip() or None,
                        city=fields['city'].get().strip() or None
                    )
                    messagebox.showinfo("Success", "Customer added successfully!", parent=dlg)
                    dlg.destroy()
                    if hasattr(self, 'refresh_customers_table'):
                        self.refresh_customers_table()
                else:
                    messagebox.showerror("Error", "add_customer function not available", parent=dlg)
            except Exception as e:
                messagebox.showerror("Error", f"Failed to add customer: {e}", parent=dlg)
        
        btn_frame = ttk.Frame(frm)
        btn_frame.pack(fill="x", pady=(20, 0))
        ttk.Button(btn_frame, text="Save", command=on_save, style="Accent.TButton").pack(side="right", padx=(5, 0))
        ttk.Button(btn_frame, text="Cancel", command=dlg.destroy).pack(side="right")
        fields['name'].focus_set()
    
    def edit_customer_dialog(self, parent, tree):
        """Dialog to edit customer."""
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a customer to edit", parent=parent)
            return
        
        vals = tree.item(sel[0])['values']
        customer_id = vals[0]
        
        try:
            customers = db.get_customers() if hasattr(db, 'get_customers') else []
            customer = next((c for c in customers if str(c.get('id')) == str(customer_id)), None)
            if not customer:
                messagebox.showerror("Error", "Customer not found", parent=parent)
                return
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load customer: {e}", parent=parent)
            return
        
        dlg = tk.Toplevel(parent)
        dlg.title("Edit Customer")
        try:
            dlg.state('zoomed')
        except:
            pass
        dlg.transient(parent)
        dlg.grab_set()
        
        frm = ttk.Frame(dlg, padding=20)
        frm.pack(fill="both", expand=True)
        
        fields = {}
        for label, key in [("Name *", "name"), ("Email", "email"), ("Phone", "phone"), 
                          ("Address", "address"), ("City", "city")]:
            ttk.Label(frm, text=label+":").pack(anchor="w", pady=(10, 0))
            ent = tk.Entry(frm, bg="white", fg="#111", font=("Segoe UI", 10), width=40,
                          relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
            ent.pack(fill="x", pady=(5, 0))
            ent.insert(0, customer.get(key, '') or '')
            fields[key] = ent
        
        def on_save():
            name = fields['name'].get().strip()
            if not name:
                messagebox.showwarning("Required", "Name is required!", parent=dlg)
                return
            
            try:
                if hasattr(db, 'update_customer'):
                    db.update_customer(
                        customer_id=int(customer_id),
                        name=name,
                        email=fields['email'].get().strip() or None,
                        phone=fields['phone'].get().strip() or None,
                        address=fields['address'].get().strip() or None,
                        city=fields['city'].get().strip() or None
                    )
                    messagebox.showinfo("Success", "Customer updated successfully!", parent=dlg)
                    dlg.destroy()
                    if hasattr(self, 'refresh_customers_table'):
                        self.refresh_customers_table()
                else:
                    messagebox.showerror("Error", "update_customer function not available", parent=dlg)
            except Exception as e:
                messagebox.showerror("Error", f"Failed to update customer: {e}", parent=dlg)
        
        btn_frame = ttk.Frame(frm)
        btn_frame.pack(fill="x", pady=(20, 0))
        ttk.Button(btn_frame, text="Save", command=on_save, style="Accent.TButton").pack(side="right", padx=(5, 0))
        ttk.Button(btn_frame, text="Cancel", command=dlg.destroy).pack(side="right")
    
    def delete_customer_action(self, parent, tree):
        """Delete selected customer."""
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a customer to delete", parent=parent)
            return
        
        vals = tree.item(sel[0])['values']
        customer_id = vals[0]
        customer_name = vals[1]
        
        if not messagebox.askyesno("Confirm Delete", f"Delete customer '{customer_name}'?\n\nThis will remove the customer record.", parent=parent):
            return
        
        try:
            if hasattr(db, 'delete_customer'):
                db.delete_customer(int(customer_id))
                messagebox.showinfo("Deleted", "Customer deleted successfully!", parent=parent)
                if hasattr(self, 'refresh_customers_table'):
                    self.refresh_customers_table()
            else:
                messagebox.showerror("Error", "delete_customer function not available", parent=parent)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to delete customer: {e}", parent=parent)
    
    def view_customer_orders(self, parent, tree):
        """View orders for selected customer."""
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a customer to view orders", parent=parent)
            return
        
        vals = tree.item(sel[0])['values']
        customer_id = vals[0]
        customer_name = vals[1]
        
        try:
            orders = db.get_customer_orders(customer_id) if hasattr(db, 'get_customer_orders') else []
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load orders: {e}", parent=parent)
            return
        
        if not orders:
            messagebox.showinfo("No Orders", f"Customer '{customer_name}' has no orders yet.", parent=parent)
            return
        
        orders_win = tk.Toplevel(parent)
        orders_win.title(f"Orders for {customer_name}")
        try:
            orders_win.state('zoomed')
        except:
            pass
        orders_win.transient(parent)
        
        frm = ttk.Frame(orders_win, padding=15)
        frm.pack(fill="both", expand=True)
        
        ttk.Label(frm, text=f"Orders for: {customer_name}", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 10))
        
        cols = ('Order No', 'Date', 'Total', 'Status')
        orders_tree = ttk.Treeview(frm, columns=cols, show='headings', height=15)
        for c in cols:
            orders_tree.heading(c, text=c)
            if c == 'Order No':
                orders_tree.column(c, width=180, anchor='center')
            elif c == 'Date':
                orders_tree.column(c, width=180, anchor='center')
            elif c == 'Total':
                orders_tree.column(c, width=120, anchor='e')
            else:
                orders_tree.column(c, width=100, anchor='center')
        
        sb = ttk.Scrollbar(frm, orient='vertical', command=orders_tree.yview)
        orders_tree.configure(yscrollcommand=sb.set)
        orders_tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        
        for o in orders:
            ono = o.get('order_no') or ''
            date = _format_date(o.get('created_at') or o.get('date') or '')
            total = f"${float(o.get('total') or 0):.2f}"
            status = o.get('status') or 'Created'
            orders_tree.insert('', 'end', values=(ono, date, total, status))
        
        ttk.Button(frm, text="Close", command=orders_win.destroy).pack(pady=(10, 0))

# ensure dialog classes exist before they're referenced later
class QuickSaleDialog(tk.Toplevel):
    def __init__(self, parent, lookup_fn):
        super().__init__(parent)
        self.title("Quick Sale")
        # Make fullscreen
        try:
            self.state('zoomed')
        except:
            pass
        try:
            self.attributes('-zoomed', True)
        except:
            pass
        try:
            self.transient(parent)
        except Exception:
            pass
        self.grab_set()
        self.update_idletasks()
        self.lookup_fn = lookup_fn
        frm = ttk.Frame(self, padding=12); frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="SKU / Barcode:").pack(anchor="w")
        self.code_ent = tk.Entry(frm, bg="white", fg="#111", insertbackground="#111", font=("Segoe UI", 10), relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
        self.code_ent.pack(fill="x", pady=4)
        ttk.Label(frm, text="Quantity:").pack(anchor="w", pady=(8,0))
        self.qty_ent = tk.Entry(frm, bg="white", fg="#111", insertbackground="#111", font=("Segoe UI", 10), relief="flat", highlightthickness=1, highlightbackground="#d6dbe3")
        self.qty_ent.pack(fill="x", pady=4); self.qty_ent.insert(0, "1")

        self.info_lbl = ttk.Label(frm, text="", foreground="#333")
        self.info_lbl.pack(anchor="w", pady=(8,4))

        btns = ttk.Frame(frm); btns.pack(fill="x", pady=(10,0))
        ttk.Button(btns, text="Lookup", command=self.on_lookup).pack(side="left", padx=4)
        ttk.Button(btns, text="Sell", command=self.on_sell).pack(side="right", padx=4)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)

        self.product = None

        # UX bindings
        self.code_ent.focus_set()
        self.bind("<Return>", lambda e: self.on_lookup())
        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def on_lookup(self):
        code = self.code_ent.get().strip()
        if not code:
            messagebox.showwarning("Input", "Enter SKU or barcode to lookup", parent=self)
            return
        try:
            prod = self.lookup_fn(code)
        except Exception:
            prod = None
        if not prod:
            self.info_lbl.config(text="Product not found")
            self.product = None
            return
        if not isinstance(prod, dict):
            try:
                prod = dict(prod)
            except Exception:
                prod = {'product_id': getattr(prod, 'product_id', None), 'name': getattr(prod, 'name', ''), 'quantity': getattr(prod, 'quantity', 0)}
        self.product = prod
        self.info_lbl.config(text=f"Found: {prod.get('name','')} — Stock: {int(prod.get('quantity') or 0)}")

    def on_sell(self):
        if not self.product:
            messagebox.showwarning("Not found", "Lookup a product first", parent=self)
            return
        try:
            q = int(self.qty_ent.get().strip())
        except Exception:
            messagebox.showwarning("Invalid", "Quantity must be integer", parent=self)
            return
        if q <= 0 or q > int(self.product.get('quantity') or 0):
            messagebox.showwarning("Invalid", "Quantity out of range", parent=self)
            return
        self.result = {'product': self.product, 'qty': q}
        self.destroy()


class LoginDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Login to SoleMate")
        
        # Remove window decorations for true fullscreen (optional - can comment out if you want title bar)
        # self.overrideredirect(True)
        
        # Make fullscreen - try multiple methods for Windows compatibility
        try:
            # Method 1: Windows zoomed state
            self.state('zoomed')
        except:
            pass
        try:
            # Method 2: Windows attributes
            self.attributes('-zoomed', True)
        except:
            pass
        try:
            # Method 3: Set geometry to screen size
            screen_width = self.winfo_screenwidth()
            screen_height = self.winfo_screenheight()
            self.geometry(f"{screen_width}x{screen_height}+0+0")
        except:
            pass
        
        # Force update to ensure fullscreen is applied
        self.update_idletasks()
        self.update()
        
        # Ensure it stays on top and focused
        self.lift()
        self.focus_force()
        
        # Color scheme (modern gradient background)
        self.COLORS = {
            'bg_gradient_start': '#0a1628',  # darker navy
            'bg_gradient_mid': '#1a2f4a',    # medium blue
            'bg_gradient_end': '#2a4a6a',    # lighter blue
            'card_bg': '#ffffff',
            'card_shadow': 'rgba(0,0,0,0.1)',
            'accent_teal': '#21a1f1',        # bright accent
            'accent_light': '#5bc0be',
            'mint_green': '#21a1f1',
            'mint_dark': '#0f7fb0',
            'text_dark': '#1a1a1a',
            'text_muted': '#6b7280',
            'border_light': '#e5e7eb',
            'input_bg': '#ffffff'
        }
        
        try:
            self.transient(parent)
        except Exception:
            pass
        self.grab_set()
        
        # Configure window background
        self.configure(bg=self.COLORS['bg_gradient_start'])
        
        # Main container with background image
        main_container = tk.Frame(self, bg=self.COLORS['bg_gradient_start'])
        main_container.pack(fill="both", expand=True)
        
        # Background canvas with shoe image
        bg_canvas = tk.Canvas(main_container, bg=self.COLORS['bg_gradient_start'], highlightthickness=0)
        bg_canvas.pack(fill="both", expand=True)
        
        # Function to draw background elements after window is ready
        def draw_background():
            try:
                # Get screen dimensions
                self.update_idletasks()
                sw = self.winfo_width() or self.winfo_screenwidth()
                sh = self.winfo_height() or self.winfo_screenheight()

                # clear canvas and fill base color
                try:
                    bg_canvas.delete("all")
                except Exception:
                    pass
                bg_canvas.create_rectangle(0, 0, sw, sh, fill=self.COLORS['bg_gradient_start'], outline="")

                # Candidate image paths (user screenshot first)
                shoe_image_path = None
                possible_paths = [
                    os.path.expanduser(r'~\Downloads\Screenshot_10-11-2025_10513_www.bing.com.jpeg'),
                    os.path.expanduser(r'~\Downloads\Screenshot_10-11-2025_10513_www.bing.com.jpg'),
                    os.path.expanduser(r'~\Downloads\leather-shoes-wooden-background_1203-7618(1).jpg'),
                    os.path.join(os.path.dirname(__file__), 'images', 'login_bg.jpg'),
                ]
                for p in possible_paths:
                    if p and os.path.exists(p):
                        shoe_image_path = p
                        # quick debug print (console)
                        print(f"Login background: found image {p}")
                        break

                # Fallback: any jpg/png in images dir
                if not shoe_image_path:
                    images_dir = os.path.join(os.path.dirname(__file__), 'images')
                    if os.path.exists(images_dir):
                        for img_file in os.listdir(images_dir):
                            if img_file.lower().endswith(('.jpg', '.jpeg', '.png')):
                                shoe_image_path = os.path.join(images_dir, img_file)
                                print(f"Login background: fallback image {shoe_image_path}")
                                break

                # If image available and Pillow present, scale to COVER the screen and center-crop
                if shoe_image_path and PIL_AVAILABLE:
                    try:
                        img = Image.open(shoe_image_path)
                        if img.mode not in ('RGB', 'RGBA'):
                            img = img.convert('RGB')

                        iw, ih = img.size
                        if iw == 0 or ih == 0:
                            raise ValueError("Invalid image size")

                        # Choose resampling filter compatibly
                        try:
                            resample = Image.Resampling.LANCZOS
                        except Exception:
                            resample = getattr(Image, "LANCZOS", getattr(Image, "ANTIALIAS", 1))

                        # scale so image covers the canvas (cover strategy)
                        scale = max(sw / iw, sh / ih)
                        new_w = max(1, int(iw * scale))
                        new_h = max(1, int(ih * scale))
                        img = img.resize((new_w, new_h), resample)

                        # center-crop to screen size
                        left = max(0, (new_w - sw) // 2)
                        top = max(0, (new_h - sh) // 2)
                        right = left + sw
                        bottom = top + sh
                        img = img.crop((left, top, right, bottom))

                        # convert to PhotoImage and draw
                        self.shoe_photo = ImageTk.PhotoImage(img)
                        bg_canvas.create_image(sw // 2, sh // 2, image=self.shoe_photo, anchor='center')

                    except Exception as e:
                        print(f"Login background image load error: {e}")
                        # keep solid fallback background
                        bg_canvas.create_rectangle(0, 0, sw, sh, fill='#1a1a1a', outline="")
                else:
                    print(f"No image for login background found (PIL_AVAILABLE={PIL_AVAILABLE})")
                    bg_canvas.create_rectangle(0, 0, sw, sh, fill='#1a1a1a', outline="")

            except Exception as e:
                print(f"Error drawing background: {e}")
                try:
                    bg_canvas.create_rectangle(0, 0, 100, 100, fill='#1a1a1a', outline="")
                except:
                    pass

        # Schedule background drawing after window is ready
        self.after(150, draw_background)
        
        # Create white card on top of canvas - centered on left side
        card_frame = tk.Frame(main_container, bg=self.COLORS['card_bg'], relief="flat", 
                             highlightthickness=0, bd=0)
        # Position card on left side with modern shadow effect
        card_width = 500
        card_height = 650
        card_frame.place(relx=0.1, rely=0.5, anchor="w", width=card_width, height=card_height)
        
        # Add shadow effect using canvas (will be drawn after window is ready)
        def draw_shadow():
            try:
                self.update_idletasks()
                screen_width = self.winfo_width() or self.winfo_screenwidth()
                screen_height = self.winfo_height() or self.winfo_screenheight()
                shadow_offset = 8
                card_x = int(screen_width * 0.1)
                card_y = int(screen_height * 0.5)
                # Use a light gray color for shadow (Tkinter doesn't support alpha in hex)
                bg_canvas.create_rectangle(
                    card_x - shadow_offset,
                    card_y - card_height//2 - shadow_offset,
                    card_x + card_width - shadow_offset,
                    card_y + card_height//2 - shadow_offset,
                    fill='#e0e0e0', outline='', width=0
                )
            except Exception:
                pass
        
        self.after(150, draw_shadow)
        
        # Header section with modern design
        header_frame = tk.Frame(card_frame, bg=self.COLORS['card_bg'])
        header_frame.pack(fill="x", padx=50, pady=(40, 30))
        
        # Logo and Title
        logo_title_frame = tk.Frame(header_frame, bg=self.COLORS['card_bg'])
        logo_title_frame.pack(anchor="w")
        
        # Modern logo with shoe icon
        logo_canvas = tk.Canvas(logo_title_frame, width=60, height=60, bg=self.COLORS['card_bg'], 
                               highlightthickness=0)
        logo_canvas.pack(side="left", padx=(0, 15))
        # Draw modern logo - rounded square with shoe symbol
        # Use a light blue color for fill (Tkinter doesn't support alpha in hex)
        logo_canvas.create_oval(5, 5, 55, 55, outline=self.COLORS['accent_teal'], 
                               width=3, fill='#e6f4fc')
        logo_canvas.create_text(30, 30, text="👟", font=("Arial", 28, "normal"))
        
        # Title
        title_frame = tk.Frame(logo_title_frame, bg=self.COLORS['card_bg'])
        title_frame.pack(side="left")
        tk.Label(title_frame, text="SoleMate", bg=self.COLORS['card_bg'], 
                fg=self.COLORS['text_dark'], font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(title_frame, text="Professional Inventory System", bg=self.COLORS['card_bg'], 
                fg=self.COLORS['text_muted'], font=("Segoe UI", 11)).pack(anchor="w")
        
        # Separator line with gradient effect
        separator = tk.Frame(card_frame, bg="#e5e7eb", height=2)
        separator.pack(fill="x", padx=50, pady=(0, 30))
        
        # Login title (no tabs needed)
        login_title = tk.Label(card_frame, text="Login", bg=self.COLORS['card_bg'],
                              fg=self.COLORS['text_dark'], font=("Segoe UI", 20, "bold"))
        login_title.pack(anchor="w", padx=50, pady=(0, 30))
        
        # Form container
        form_container = tk.Frame(card_frame, bg=self.COLORS['card_bg'])
        form_container.pack(fill="both", expand=True, padx=40, pady=(0, 30))
        
        # Login form
        self.login_form = tk.Frame(form_container, bg=self.COLORS['card_bg'])
        self.login_form.pack(fill="both", expand=True)
        
        # Email/Phone input - Modern design
        email_frame = tk.Frame(self.login_form, bg=self.COLORS['card_bg'])
        email_frame.pack(fill="x", pady=(0, 20))
        
        tk.Label(email_frame, text="Email or Phone", bg=self.COLORS['card_bg'],
                fg=self.COLORS['text_dark'], font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        
        # Input with icon
        input_frame = tk.Frame(email_frame, bg=self.COLORS['card_bg'])
        input_frame.pack(fill="x")
        
        # Icon frame
        icon_frame = tk.Frame(input_frame, bg="#f3f4f6", width=50)
        icon_frame.pack(side="left", fill="y")
        icon_frame.pack_propagate(False)
        
        icon_label = tk.Label(icon_frame, text="👤", bg="#f3f4f6",
                             font=("Arial", 16))
        icon_label.pack(expand=True, pady=8)
        
        self.email_entry = tk.Entry(input_frame, font=("Segoe UI", 13), relief="flat",
                                    bg=self.COLORS['input_bg'], fg="#1a1a1a",
                                    insertbackground=self.COLORS['accent_teal'],
                                    highlightthickness=2, highlightcolor=self.COLORS['accent_teal'],
                                    highlightbackground="#e5e7eb", bd=0)
        self.email_entry.pack(side="left", fill="both", expand=True, ipady=14, padx=(0, 0))
        self.email_entry.insert(0, "Enter your email or phone")
        self.email_entry.bind("<FocusIn>", self.on_email_focus_in)
        self.email_entry.bind("<FocusOut>", self.on_email_focus_out)
        
        # Password input - Modern design
        pwd_frame = tk.Frame(self.login_form, bg=self.COLORS['card_bg'])
        pwd_frame.pack(fill="x", pady=(0, 15))
        
        tk.Label(pwd_frame, text="Password", bg=self.COLORS['card_bg'],
                fg=self.COLORS['text_dark'], font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        
        # Password input with icon
        pwd_input_frame = tk.Frame(pwd_frame, bg=self.COLORS['card_bg'])
        pwd_input_frame.pack(fill="x")
        
        pwd_icon_frame = tk.Frame(pwd_input_frame, bg="#f3f4f6", width=50)
        pwd_icon_frame.pack(side="left", fill="y")
        pwd_icon_frame.pack_propagate(False)
        
        pwd_icon_label = tk.Label(pwd_icon_frame, text="🔒", bg="#f3f4f6",
                                 font=("Arial", 16))
        pwd_icon_label.pack(expand=True, pady=8)
        
        # Do NOT mask initially so placeholder text is readable. Focus handlers will enable masking.
        self.password_entry = tk.Entry(pwd_input_frame, font=("Segoe UI", 13), relief="flat",
                                        bg=self.COLORS['input_bg'], fg="#1a1a1a", show="",
                                        insertbackground=self.COLORS['accent_teal'],
                                        highlightthickness=2, highlightcolor=self.COLORS['accent_teal'],
                                        highlightbackground="#e5e7eb", bd=0)
        self.password_entry.pack(side="left", fill="both", expand=True, ipady=14)
        self.password_entry.insert(0, "Enter your password")
        self.password_entry.bind("<FocusIn>", self.on_password_focus_in)
        self.password_entry.bind("<FocusOut>", self.on_password_focus_out)
        
        # Show password checkbox
        self.show_pwd_var = tk.BooleanVar()
        show_pwd_frame = tk.Frame(pwd_input_frame, bg=self.COLORS['card_bg'])
        show_pwd_frame.pack(side="right", padx=5)
        self.show_pwd_check = tk.Checkbutton(show_pwd_frame, text="👁 Show", variable=self.show_pwd_var,
                                            bg=self.COLORS['card_bg'], activebackground=self.COLORS['card_bg'],
                                            command=self.toggle_password, font=("Segoe UI", 9),
                                            cursor="hand2", fg=self.COLORS['text_muted'])
        self.show_pwd_check.pack()
        
        # Forgot password link
        forgot_link = tk.Label(self.login_form, text="Forgot your password?", 
                              bg=self.COLORS['card_bg'], fg=self.COLORS['accent_teal'],
                              font=("Segoe UI", 10, "normal"), cursor="hand2")
        forgot_link.pack(anchor="w", pady=(5, 25))
        forgot_link.bind("<Button-1>", lambda e: messagebox.showinfo("Forgot Password", 
                              "Password reset feature. Contact admin.", parent=self))
        forgot_link.bind("<Enter>", lambda e, w=forgot_link: w.config(fg=self.COLORS['mint_dark'], underline=True))
        forgot_link.bind("<Leave>", lambda e, w=forgot_link: w.config(fg=self.COLORS['accent_teal'], underline=False))
        
        # Login button - Modern large button
        login_btn = tk.Button(self.login_form, text="Login →", bg=self.COLORS['mint_green'],
                             fg="white", font=("Segoe UI", 14, "bold"), relief="flat",
                             padx=40, pady=16, cursor="hand2", bd=0,
                             command=self.on_login, activebackground=self.COLORS['mint_dark'])
        login_btn.pack(fill="x", pady=(0, 15))
        
        # Add hover effect
        login_btn.bind("<Enter>", lambda e: login_btn.config(bg=self.COLORS['mint_dark']))
        login_btn.bind("<Leave>", lambda e: login_btn.config(bg=self.COLORS['mint_green']))
        
        self.result = None
        
        # Focus and key bindings
        self.email_entry.focus_set()
        self.bind("<Return>", lambda e: self.on_login())
        self.bind("<Escape>", lambda e: self.on_cancel())
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

    def on_email_focus_in(self, e):
        placeholder = "Enter your email or phone"
        if self.email_entry.get() == placeholder:
            self.email_entry.delete(0, tk.END)
            self.email_entry.config(fg="#1a1a1a")
    
    def on_email_focus_out(self, e):
        if not self.email_entry.get():
            self.email_entry.insert(0, "Enter your email or phone")
            self.email_entry.config(fg="#6b7280")
    
    def on_password_focus_in(self, e):
        placeholder = "Enter your password"
        if self.password_entry.get() == placeholder:
            self.password_entry.delete(0, tk.END)
            self.password_entry.config(fg="#1a1a1a", show="*")
    
    def on_password_focus_out(self, e):
        if not self.password_entry.get():
            self.password_entry.insert(0, "Enter your password")
            self.password_entry.config(fg="#6b7280", show="")
    
    def toggle_password(self):
        current = self.password_entry.get()
        placeholder = "Enter your password"
        if self.show_pwd_var.get():
            self.password_entry.config(show="")
        else:
            if current and current != placeholder:
                self.password_entry.config(show="*")
    
    def on_nav_click(self, link):
        messagebox.showinfo("Navigation", f"{link} - Feature coming soon", parent=self)

    def on_login(self):
        email_phone = self.email_entry.get().strip()
        pwd = self.password_entry.get().strip()
        
        # Remove placeholder text if present
        if email_phone == "Enter your email or phone":
            email_phone = ""
        if pwd == "Enter your password":
            pwd = ""
        
        if not email_phone or not pwd:
            messagebox.showwarning("Missing", "Please fill in all fields", parent=self)
            return

        # Use email/phone as username for authentication
        user = email_phone
        auth_fn = getattr(db, "authenticate", None)
        try:
            if callable(auth_fn):
                res = auth_fn(user, pwd)
                # support boolean or (ok, info)
                if isinstance(res, tuple):
                    ok, info = res
                else:
                    ok, info = bool(res), None
                if ok:
                    self.result = {"username": user, "info": info if isinstance(info, dict) else None}
                    self.destroy()
                    return
                messagebox.showerror("Login Failed", "Invalid username or password.", parent=self)
                return
        except Exception:
            pass

        # Fallback to admin/admin
        if user == "admin" and pwd == "admin":
            self.result = {"username": "admin", "info": None}
            self.destroy()
            return

        fallback_ok = getattr(db, "ALLOW_ANY_LOGIN", False)
        if fallback_ok:
            self.result = {"username": user, "info": None}
            self.destroy()
            return

        messagebox.showerror("Login Failed", "Invalid credentials. Please try again.", parent=self)

    def on_cancel(self):
        self.result = None
        self.destroy()


def main():
    # Create the main window
    root = tk.Tk()
    
    # Set minimum window size
    root.minsize(1024, 768)
    
    # Create and run the login dialog
    login_dialog = LoginDialog(root)
    root.wait_window(login_dialog)
    
    # Check if login was successful
    if login_dialog.result:
        # Create and run the main application
        app = ShoeShopApp(root, login_dialog.result)
        root.mainloop()
    else:
        root.destroy()


if __name__ == "__main__":
    main()
