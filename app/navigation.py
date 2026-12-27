# key -> label, description, icon, colour, implemented
MODULES = {
    "overview": ("Overview", "Business activity", "grid", "mint", True),
    "customers": ("Customers", "Find student accounts", "users", "blue", True),
    "suppliers": ("Shops", "Manage suppliers", "store", "gold", False),
    "inventory": ("Inventory", "Products & availability", "box", "mint", False),
    "windows": ("Order windows", "Schedules & cutoffs", "clock", "purple", False),
    "orders": ("Orders", "Master order list", "list", "rose", False),
    "procurement": ("Procurement", "Supplier purchase sheets", "cart", "blue", False),
    "packing": ("Packaging", "Packing by customer", "box", "gold", False),
    "delivery": ("Delivery", "Pickup & QR handover", "truck", "mint", False),
    "finance": ("Finance", "Sales, costs & profit", "wallet", "purple", False),
    "pricing": ("Pricing", "Markups & price history", "tag", "rose", False),
    "payments": ("Payments", "Paystack & refunds", "wallet", "blue", False),
    "staff": ("Staff & access", "Roles & permissions", "users", "gold", False),
    "messages": ("Notifications", "In-app & WhatsApp", "bell", "mint", False),
    "reports": ("Reports", "Operational reports", "chart", "purple", False),
    "activity": ("Activity", "Latest account events", "clock", "blue", True),
    "profile": ("My account", "Administrator profile", "user", "mint", True),
    "settings": ("Settings", "Display preferences", "gear", "gold", True),
}
SHOP = {
    "home": ("Home", "", "store", "mint", True),
    "cart": ("Cart", "Items will appear here when shopping opens.", "cart", "gold", False),
    "orders": ("Orders", "Your order history will appear here after checkout opens.", "list", "blue", False),
    "profile": ("Profile", "", "user", "mint", True),
}
