"""
SoleMate Shoe Shop - Entry point
"""
from main_gui import *

if __name__ == "__main__":
    import tkinter as tk
    root = tk.Tk()
    login = LoginDialog(root)
    root.wait_window(login)
    
    if not getattr(login, "result", None):
        root.destroy()
        print("Login cancelled or failed. Exiting.")
        sys.exit(1)
    
    current_user = login.result
    try:
        root.deiconify()
        root.update_idletasks()
    except Exception:
        pass
    
    app = ShoeShopApp(root, current_user=current_user)
    root.mainloop()
