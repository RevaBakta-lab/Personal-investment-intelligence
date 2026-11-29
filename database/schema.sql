-- Schema versi 1 (baseline). Perubahan berikutnya ditulis sebagai file
-- migrations/002_nama.sql, 003_nama.sql, dst. Jangan ubah file ini setelah dipakai.

CREATE TABLE assets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker     TEXT NOT NULL UNIQUE,          -- contoh: BBRI.JK, VTI, BTC-USD
    name       TEXT NOT NULL,
    category   TEXT NOT NULL CHECK (category IN
               ('Indonesian stocks','US stocks','ETF','Cryptocurrency',
                'Mutual funds','Cash','Other')),
    market     TEXT NOT NULL DEFAULT '',      -- contoh: IDX, NASDAQ, CRYPTO
    currency   TEXT NOT NULL,                 -- mata uang ASLI aset
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE transactions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id         INTEGER NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN
                     ('BUY','SELL','DIVIDEND','DEPOSIT','WITHDRAWAL','FEE','SPLIT')),
    quantity         REAL NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    price            REAL NOT NULL DEFAULT 0 CHECK (price >= 0),   -- per unit, mata uang asli
    fee              REAL NOT NULL DEFAULT 0 CHECK (fee >= 0),
    currency         TEXT NOT NULL,
    exchange_rate    REAL NOT NULL DEFAULT 1 CHECK (exchange_rate > 0), -- ke base currency
    transaction_date TEXT NOT NULL,           -- format ISO: YYYY-MM-DD
    notes            TEXT NOT NULL DEFAULT ''
);

CREATE TABLE price_history (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id  INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    price     REAL NOT NULL CHECK (price >= 0),
    currency  TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    source    TEXT NOT NULL DEFAULT 'manual',  -- yfinance / manual
    UNIQUE (asset_id, timestamp, source)
);

CREATE TABLE dividends (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id      INTEGER NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
    amount        REAL NOT NULL CHECK (amount >= 0),   -- sebelum pajak
    tax           REAL NOT NULL DEFAULT 0 CHECK (tax >= 0),
    currency      TEXT NOT NULL,
    received_date TEXT NOT NULL
);

CREATE TABLE settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE financial_goals (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT NOT NULL,
    target_amount        REAL NOT NULL CHECK (target_amount > 0),
    target_date          TEXT,
    monthly_contribution REAL NOT NULL DEFAULT 0 CHECK (monthly_contribution >= 0)
);

CREATE INDEX idx_transactions_asset ON transactions(asset_id);
CREATE INDEX idx_transactions_date  ON transactions(transaction_date);
CREATE INDEX idx_prices_asset_time  ON price_history(asset_id, timestamp);

INSERT INTO settings (key, value) VALUES
    ('base_currency', 'IDR'),
    ('theme', 'dark'),
    ('data_refresh_settings', '{"auto_refresh": false, "interval_minutes": 60}');
