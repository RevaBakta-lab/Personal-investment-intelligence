"""Format tabel: angka rapi, profit hijau, loss merah."""
from utils.formatting import format_currency


def _color(value):
    if value is None or value != value:      # None atau NaN
        return ""
    return "color: #10b981" if value > 0 else "color: #ef4444" if value < 0 else ""


def style_table(df, money=(), percent=(), signed_percent=(), number=(), color=(), base="IDR"):
    """Kembalikan pandas Styler. Kolom di `money` diformat sebagai mata uang base."""
    formats = {}
    for c in money:
        formats[c] = lambda v, b=base: format_currency(v, b)
    for c in percent:
        formats[c] = lambda v: f"{v:.1f}%"
    for c in signed_percent:
        formats[c] = lambda v: f"{v:+.2f}%"
    for c in number:
        formats[c] = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".")
    styler = df.style.format(formats, na_rep="-").hide(axis="index")
    return styler.map(_color, subset=list(color)) if color else styler


def positions_view(positions, base):
    """Tabel posisi untuk Portfolio dan Dashboard (hanya posisi yang masih dipegang)."""
    open_ = positions[positions.quantity > 0].copy()
    status = open_.apply(lambda r: "Cash" if r.price_source == "cash"
                         else "Estimasi" if r.price_source == "last_transaction"
                         else "Stale" if r.stale else "OK", axis=1)
    view = open_.assign(status=status)[
        ["ticker", "name", "category", "currency", "quantity", "avg_cost", "price", "status",
         "market_value", "allocation_pct", "unrealized_pct", "unrealized_pl"]]
    view.columns = ["Asset", "Name", "Class", "Cur", "Quantity", "Avg cost", "Price", "Price status",
                    "Market value", "Allocation", "Return", "P/L"]
    return style_table(view, money=["Market value", "P/L"], percent=["Allocation"],
                       signed_percent=["Return"], number=["Quantity", "Avg cost", "Price"],
                       color=["Return", "P/L"], base=base)
