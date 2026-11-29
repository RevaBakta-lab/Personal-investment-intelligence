"""Grafik Plotly bertema gelap. Setiap fungsi mengembalikan figure siap tampil."""
import plotly.graph_objects as go

EMERALD, RED = "#10b981", "#ef4444"
PALETTE = ["#10b981", "#3b82f6", "#f59e0b", "#a78bfa", "#ec4899", "#14b8a6", "#f97316", "#94a3b8"]


def _style(fig, title=None, height=360):
    fig.update_layout(title=title, template="plotly_dark", height=height,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      margin=dict(l=10, r=10, t=50 if title else 20, b=10),
                      legend=dict(orientation="h", y=-0.15))
    return fig


def growth_chart(df):
    """df berindeks tanggal dengan kolom value dan invested."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df.index, y=df.value, name="Nilai investasi",
                             line=dict(color=EMERALD, width=2)))
    fig.add_trace(go.Scatter(x=df.index, y=df.invested, name="Modal ditanam",
                             line=dict(color="#94a3b8", width=1.5, dash="dash")))
    return _style(fig, "Portfolio Growth")


def donut(labels, values, title):
    fig = go.Figure(go.Pie(labels=list(labels), values=list(values), hole=0.55,
                           marker=dict(colors=PALETTE), textinfo="label+percent"))
    return _style(fig, title)


def bar_chart(x, y, title, signed=False):
    colors = [EMERALD if v >= 0 else RED for v in y] if signed else EMERALD
    return _style(go.Figure(go.Bar(x=list(x), y=list(y), marker_color=colors)), title, 320)


def line_chart(df, title):
    fig = go.Figure()
    for i, column in enumerate(df.columns):
        fig.add_trace(go.Scatter(x=df.index, y=df[column], name=str(column),
                                 line=dict(color=PALETTE[i % len(PALETTE)], width=1.5)))
    return _style(fig, title)


def heatmap(corr):
    fig = go.Figure(go.Heatmap(z=corr.values, x=list(corr.columns), y=list(corr.index),
                               zmin=-1, zmax=1, colorscale="RdYlGn",
                               text=corr.round(2).values, texttemplate="%{text}"))
    return _style(fig, "Correlation Matrix", 400)


def fan_chart(bands, title="Kemungkinan nilai portofolio"):
    """bands: kolom p10, p25, p50, p75, p90 per bulan."""
    years = bands.index / 12
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=years, y=bands.p90, name="P90", line=dict(color="#34d399", width=1)))
    fig.add_trace(go.Scatter(x=years, y=bands.p10, name="P10", line=dict(color="#f87171", width=1),
                             fill="tonexty", fillcolor="rgba(148,163,184,0.15)"))
    fig.add_trace(go.Scatter(x=years, y=bands.p75, name="P75", line=dict(color="#34d399", width=1, dash="dot")))
    fig.add_trace(go.Scatter(x=years, y=bands.p25, name="P25", line=dict(color="#f87171", width=1, dash="dot"),
                             fill="tonexty", fillcolor="rgba(148,163,184,0.25)"))
    fig.add_trace(go.Scatter(x=years, y=bands.p50, name="Median", line=dict(color="#ffffff", width=2)))
    fig.update_xaxes(title="Tahun")
    return _style(fig, title)


def histogram(values, title, target=None):
    fig = go.Figure(go.Histogram(x=list(values), marker_color=EMERALD, nbinsx=60))
    if target:
        fig.add_vline(x=target, line_dash="dash", line_color="#f59e0b")
    return _style(fig, title, 320)
