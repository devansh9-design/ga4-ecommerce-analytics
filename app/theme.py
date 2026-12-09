"""Chart styling: one palette, one Plotly template, fixed colour per entity."""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SURFACE = "#ffffff"
# Categorical slots, in fixed order (validated reference palette, light mode).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2",
          "#ec4647"]
MUTED = "#b3b3b3"
# Sequential blue ramp (light -> dark) for heatmaps.
SEQ_BLUE = ["#eef5fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac",
            "#0e3d7e"]
DATA_LABEL = "Data: GA4 sample, Nov 2020–Jan 2021"

pio.templates["ga4"] = go.layout.Template(
    layout=go.Layout(
        font=dict(family="Inter, Segoe UI, sans-serif", size=13, color=TEXT),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        colorway=SERIES,
        margin=dict(l=8, r=8, t=48, b=8),
        title=dict(font=dict(size=15, color=TEXT), x=0, xanchor="left"),
        xaxis=dict(gridcolor=GRID, linecolor=GRID, zeroline=False, tickfont=dict(color=TEXT_2),
                   title=dict(font=dict(color=TEXT_2))),
        yaxis=dict(gridcolor=GRID, linecolor=GRID, zeroline=False, tickfont=dict(color=TEXT_2),
                   title=dict(font=dict(color=TEXT_2))),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                    title=dict(text="")),
        hoverlabel=dict(bgcolor=SURFACE, font=dict(color=TEXT), bordercolor=GRID),
        bargap=0.25,
    )
)
pio.templates.default = "plotly_white+ga4"


def color_map(categories) -> dict[str, str]:
    """Colour follows the entity: sorted full category list -> fixed slot. Past 8 -> grey."""
    cats = sorted({str(c) for c in categories})
    return {c: (SERIES[i] if i < len(SERIES) else MUTED) for i, c in enumerate(cats)}


def style(fig: go.Figure, height: int = 380) -> go.Figure:
    fig.update_layout(height=height)
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    fig.update_traces(line_width=2, selector=dict(type="scatter", mode="lines"))
    return fig


def pct(x: float, d: int = 2) -> str:
    return "–" if x != x else f"{x * 100:.{d}f}%"


def usd(x: float, d: int = 0) -> str:
    return "–" if x != x else f"${x:,.{d}f}"
