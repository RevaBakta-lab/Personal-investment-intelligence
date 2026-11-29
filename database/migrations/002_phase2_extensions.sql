-- Kurs mata uang (disimpan terpisah dari harga aset)
CREATE TABLE fx_rates (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    base      TEXT NOT NULL,                       -- contoh: USD
    quote     TEXT NOT NULL,                       -- contoh: IDR  (1 USD = rate IDR)
    rate      REAL NOT NULL CHECK (rate > 0),
    timestamp TEXT NOT NULL,
    source    TEXT NOT NULL DEFAULT 'manual'       -- yfinance / manual
);
CREATE INDEX idx_fx_pair_time ON fx_rates(base, quote, timestamp);

-- Data tambahan untuk analisis alokasi per negara / sektor
ALTER TABLE assets ADD COLUMN country TEXT NOT NULL DEFAULT '';
ALTER TABLE assets ADD COLUMN sector  TEXT NOT NULL DEFAULT '';

-- Data tambahan untuk Financial Goals
ALTER TABLE financial_goals ADD COLUMN current_amount  REAL NOT NULL DEFAULT 0;
ALTER TABLE financial_goals ADD COLUMN expected_return REAL NOT NULL DEFAULT 0.08;
