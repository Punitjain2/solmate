PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    brand TEXT,
    gender TEXT,
    price REAL NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shoe_id INTEGER NOT NULL REFERENCES shoes(id) ON DELETE CASCADE,
    size REAL NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    UNIQUE(shoe_id, size)
);

CREATE INDEX IF NOT EXISTS idx_inventory_shoe ON inventory(shoe_id);
