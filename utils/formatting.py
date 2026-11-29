"""Format angka untuk ditampilkan. Tidak mengubah nilai yang disimpan."""


def format_currency(amount, currency="IDR"):
    """IDR -> 'Rp8.000.000', USD -> '$1,234.50', lainnya -> 'EUR 1,234.50'."""
    value = abs(amount)
    if currency == "IDR":
        sign = "-" if amount < 0 and round(value) != 0 else ""
        return f"{sign}Rp{value:,.0f}".replace(",", ".")
    sign = "-" if amount < 0 and round(value, 2) != 0 else ""
    if currency == "USD":
        return f"{sign}${value:,.2f}"
    return f"{sign}{currency} {value:,.2f}"


def format_percent(value, decimals=2):
    return f"{value:.{decimals}f}%"
