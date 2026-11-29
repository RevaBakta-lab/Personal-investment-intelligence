"""Konstanta dan pengecekan input sederhana."""

SUPPORTED_CURRENCIES = ["IDR", "USD", "EUR", "SGD", "JPY"]
ASSET_CATEGORIES = ["Indonesian stocks", "US stocks", "ETF", "Cryptocurrency",
                    "Mutual funds", "Cash", "Other"]
TRANSACTION_TYPES = ["BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "FEE", "SPLIT"]


def is_valid_currency(code):
    return code in SUPPORTED_CURRENCIES


def normalize_ticker(ticker):
    """' bbri.jk ' -> 'BBRI.JK'."""
    return ticker.strip().upper()
