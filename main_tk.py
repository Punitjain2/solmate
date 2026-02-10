import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import os, shutil, datetime
import db

# Add: optional Pillow import (graceful fallback if not installed)
try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except Exception:
    Image = None
    ImageTk = None
    PIL_AVAILABLE = False

# New: robust db fetch helper (tries multiple names and normalizes rows)
def _fetch_products_from_db():
    candidate_names = (
        'get_products', 'get_all_products', 'get_all_shoes',
        'list_products', 'fetch_products', 'products',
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
            normalized.append({'product_id': None, 'sku': '', 'name': str(r), 'brand': '', 'size': '', 'price': 0.0, 'quantity': 0})
    return normalized

# Small reusable Card widget for KPIs
class Card(ttk.Frame):
    def __init__(self, parent, title, value, accent="#2196F3", **kwargs):
        super().__init__(parent, style="Card.TFrame", padding=(12,10))
        self.accent = accent
        ttk.Label(self, text=title, style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self, text=value, style="CardValue.TLabel").pack(anchor="w", pady=(6,0))
        # small accent bar
        bar = tk.Frame(self, bg=accent, height=4)
        bar.pack(fill="x", side="bottom", pady=(8,0))

class ShoeShopApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Shoe Shop — Dashboard")
        self.root.geometry("1200x760")
        self.images_dir = os.path.join(os.path.dirname(__file__), "images")
        os.makedirs(self.images_dir, exist_ok=True)

        # --- Style setup
        style = ttk.Style()
        style.theme_use("clam")
        # fonts and colors
        style.configure("Sidebar.TFrame", background="#2F3B52")
        style.configure("Header.TFrame", background="#FFFFFF")
        style.configure("Card.TFrame", background="#FFFFFF", relief="flat")
        style.configure("CardTitle.TLabel", background="#FFFFFF", foreground="#6B7280", font=("Segoe UI", 9))
        style.configure("CardValue.TLabel", background="#FFFFFF", foreground="#111827", font=("Segoe UI", 20, "bold"))
        # small sidebar label style must include widget class suffix
        style.configure("Sidebar.TLabel", background="#2F3B52", foreground="#FFFFFF", font=("Segoe UI", 16, "bold"))
        style.configure("Sidebar.TSmall.TLabel", background="#2F3B52", foreground="#9AA7C7", font=("Segoe UI", 9))
        style.configure("TButton", padding=6)
        style.configure("Search.TEntry", padding=6, relief="flat")
        style.configure("Treeview", font=("Segoe UI", 10), rowheight=38)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

        # overall frames: sidebar + main
        container = ttk.Frame(root)
        container.pack(fill="both", expand=True)

        sidebar = ttk.Frame(container, width=220, style="Sidebar.TFrame")
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        main = ttk.Frame(container, padding=12)
        main.pack(side="left", fill="both", expand=True)

        # Sidebar content (logo + nav)
        logo = ttk.Label(sidebar, text="ShoeShop", style="Sidebar.TLabel")
        logo.pack(pady=(18,8), padx=12, anchor="w")
        ttk.Label(sidebar, text="Inventory", style="Sidebar.TSmall.TLabel").pack(anchor="w", padx=12, pady=(0,8))

        nav_buttons = [
            ("Dashboard", self.load_products),
            ("Products", self.load_products),
            ("Orders", lambda: messagebox.showinfo("Orders", "Orders view (placeholder)")),
            ("Customers", lambda: messagebox.showinfo("Customers", "Customers view (placeholder)")),
        ]
        for n, cmd in nav_buttons:
            btn = ttk.Button(sidebar, text="  " + n, command=cmd, style="TButton")
            btn.pack(fill="x", padx=12, pady=6)

        ttk.Separator(sidebar).pack(fill="x", padx=12, pady=12)
        ttk.Label(sidebar, text="Quick Actions", style="Sidebar.TSmall.TLabel").pack(anchor="w", padx=12)

        ttk.Button(sidebar, text="Add Product", command=self.add_product).pack(fill="x", padx=12, pady=6)
        ttk.Button(sidebar, text="Create Sale", command=self.create_sale).pack(fill="x", padx=12, pady=6)

        # Header (search + actions)
        header = ttk.Frame(main, height=64, style="Header.TFrame")
        header.pack(fill="x", pady=(0,10))
        header.pack_propagate(False)
        title = ttk.Label(header, text="Dashboard", font=("Segoe UI", 14, "bold"))
        title.pack(side="left")
        # search entry
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(header, textvariable=self.search_var, width=36, style="Search.TEntry")
        search_entry.pack(side="right", padx=6, pady=12)
        search_entry.insert(0, "Search products (name / sku / brand)...")
        search_entry.bind("<FocusIn>", lambda e: search_entry.delete(0, tk.END))
        ttk.Button(header, text="Refresh", command=self.load_products).pack(side="right", padx=6)

        # KPI cards
        cards_frame = ttk.Frame(main)
        cards_frame.pack(fill="x", pady=(0,12))
        self.card_total = Card(cards_frame, "Total Products", "0", accent="#10B981")
        self.card_total.pack(side="left", padx=6, pady=6, expand=True, fill="x")
        self.card_stock = Card(cards_frame, "Total Stock", "0", accent="#F59E0B")
        self.card_stock.pack(side="left", padx=6, pady=6, expand=True, fill="x")
        self.card_orders = Card(cards_frame, "Recent Orders", "—", accent="#EF4444")
        self.card_orders.pack(side="left", padx=6, pady=6, expand=True, fill="x")

        # Table area with heading
        tbl_frame = ttk.Frame(main)
        tbl_frame.pack(fill="both", expand=True)

        ttk.Label(tbl_frame, text="Products", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0,8))

        # Treeview (with image column)
        columns = ("ID","SKU","Name","Brand","Size","Price","Stock")
        self.tree = ttk.Treeview(tbl_frame, columns=columns, show="headings")
        for col in columns:
            self.tree.heading(col, text=col)
            if col == "Name":
                self.tree.column(col, width=360, anchor="w")
            elif col == "Price":
                self.tree.column(col, width=90, anchor="e")
            else:
                self.tree.column(col, width=100, anchor="center")
        self.tree.pack(fill="both", expand=True)

        # table scrollbar
        sb = ttk.Scrollbar(tbl_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

        # bottom action buttons
        footer = ttk.Frame(main)
        footer.pack(fill="x", pady=8)
        ttk.Button(footer, text="Add Product", command=self.add_product).pack(side="left", padx=6)
        ttk.Button(footer, text="Create Sale", command=self.create_sale).pack(side="left", padx=6)
        ttk.Button(footer, text="Export CSV", command=lambda: messagebox.showinfo("Export", "Export not implemented")).pack(side="right", padx=6)

        # image cache to prevent GC
        self._image_cache = {}
        self.load_products()

    # ...existing load_products / add_product / create_sale logic, adapted to new UI ...
    def load_products(self):
        rows = _fetch_products_from_db() or []
        # Update KPI cards
        total_products = len(rows)
        total_stock = sum(int(r.get("quantity") or 0) for r in rows)
        self.card_total.children.clear() if hasattr(self.card_total, "children") else None
        # update labels by destroying/recreating for simplicity
        for widget in self.card_total.winfo_children(): widget.destroy()
        ttk.Label(self.card_total, text="Total Products", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self.card_total, text=str(total_products), style="CardValue.TLabel").pack(anchor="w", pady=(6,0))
        tk.Frame(self.card_total, bg=self.card_total.accent, height=4).pack(fill="x", side="bottom", pady=(8,0))

        for widget in self.card_stock.winfo_children(): widget.destroy()
        ttk.Label(self.card_stock, text="Total Stock", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self.card_stock, text=str(total_stock), style="CardValue.TLabel").pack(anchor="w", pady=(6,0))
        tk.Frame(self.card_stock, bg=self.card_stock.accent, height=4).pack(fill="x", side="bottom", pady=(8,0))

        # populate table
        for it in self.tree.get_children(): self.tree.delete(it)
        self._image_cache.clear()
        for r in rows:
            pid = r.get("product_id") or r.get("id") or ""
            sku = r.get("sku") or ""
            name = r.get("name") or ""
            brand = r.get("brand") or ""
            size = r.get("size") or ""
            price = r.get("price")
            qty = r.get("quantity")
            price_text = f"{float(price):.2f}" if price is not None else "0.00"
            qty_text = str(int(qty)) if qty is not None else "0"
            vals = (pid, sku, name, brand, size, price_text, qty_text)
            iid = self.tree.insert("", "end", values=vals)
            # load thumbnail into cache (not shown in columns but kept for potential future use)
            img_name = r.get("image_path") or ""
            if img_name and PIL_AVAILABLE:
                p = os.path.join(self.images_dir, img_name)
                if os.path.exists(p):
                    try:
                        img = Image.open(p)
                        img.thumbnail((48,48))
                        photo = ImageTk.PhotoImage(img)
                        self._image_cache[iid] = photo
                        # optional: set image on item if desired
                        # self.tree.item(iid, image=photo)
                    except Exception:
                        pass
            # if PIL not available we simply skip thumbnails (no crash)
        self.tree.update_idletasks()

    def add_product(self):
        # reuse previous dialog logic but adapted to new layout
        dlg = tk.Toplevel(self.root)
        dlg.title("Add Product")
        dlg.geometry("420x540")
        dlg.transient(self.root); dlg.grab_set()
        frm = ttk.Frame(dlg, padding=12); frm.pack(fill="both", expand=True)
        # image preview
        preview_lbl = ttk.Label(frm)
        preview_lbl.pack(pady=6)
        preview_path = {"p": None}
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
                img = Image.open(fp); img.thumbnail((180,180))
                photo = ImageTk.PhotoImage(img)
                preview_lbl.configure(image=photo); preview_lbl.image = photo
                preview_path["p"] = fp
            except Exception as e:
                messagebox.showwarning("Image", f"Failed to open image: {e}")
        ttk.Button(frm, text="Choose Image", command=choose_image).pack(pady=6)

        fields = {}
        for label, key, defval in [("SKU","sku",""),("Name","name",""),("Brand","brand",""),("Size","size",""),("Price","price","0"),("Initial Qty","qty","0")]:
            ttk.Label(frm, text=label+":").pack(anchor="w", pady=(6,0))
            ent = ttk.Entry(frm); ent.pack(fill="x"); ent.insert(0, defval)
            fields[key] = ent

        def on_save():
            sku = fields["sku"].get().strip()
            name = fields["name"].get().strip()
            brand = fields["brand"].get().strip()
            size = fields["size"].get().strip()
            try:
                price = float(fields["price"].get().strip() or "0")
                qty = int(fields["qty"].get().strip() or "0")
            except Exception:
                messagebox.showwarning("Invalid", "Price/Qty invalid"); return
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
                try:
                    add_fn(sku, name, brand, size, "", price, price, initial_qty=qty, image_path=img_fname)
                except TypeError:
                    try:
                        add_fn(sku, name, brand, size, "", price, price, initial_qty=qty)
                    except TypeError:
                        add_fn(sku, name, brand, size, "", price, price, qty)
                messagebox.showinfo("Added", "Product added")
                dlg.destroy(); self.load_products()
            except Exception as e:
                messagebox.showerror("DB Error", str(e))

        ttk.Button(frm, text="Save", command=on_save).pack(pady=12)
        ttk.Button(frm, text="Cancel", command=dlg.destroy).pack()

    def create_sale(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Please select a product"); return
        item = self.tree.item(sel[0])["values"]
        try:
            pid = item[0]; name = item[2]; stock = int(item[6]); unit_price = float(item[5])
        except Exception:
            messagebox.showerror("Data", "Invalid row data"); return
        if stock <= 0:
            messagebox.showwarning("Stock", "Out of stock"); return
        dlg = tk.Toplevel(self.root); dlg.title("Create Sale"); dlg.geometry("320x220"); dlg.transient(self.root); dlg.grab_set()
        frm = ttk.Frame(dlg, padding=10); frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"{name}").pack(); ttk.Label(frm, text=f"Available: {stock}").pack()
        ttk.Label(frm, text="Quantity:").pack(anchor="w"); q_ent = ttk.Entry(frm); q_ent.pack(fill="x"); q_ent.insert(0,"1")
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
        ttk.Button(frm, text="Create Sale", command=on_create).pack(pady=8)
        ttk.Button(frm, text="Cancel", command=dlg.destroy).pack()

if __name__ == "__main__":
    if hasattr(db, "initialize_db"):
        try: db.initialize_db()
        except Exception: pass
    root = tk.Tk()
    app = ShoeShopApp(root)
    root.mainloop()
