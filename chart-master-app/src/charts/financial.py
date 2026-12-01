"""Financial trace types: candlestick, ohlc."""

import numpy as np
import plotly.graph_objects as go

from src import data
from src.theme import finalize

CATEGORY = "Financial"


def build_candlestick():
    d = data.candlestick_data()
    fig = go.Figure(
        go.Candlestick(
            x=d["dates"], open=d["open"], high=d["high"], low=d["low"], close=d["close"],
            increasing=dict(line=dict(color="#0ca678", width=1.5), fillcolor="#63e6be"),
            decreasing=dict(line=dict(color="#e03131", width=1.5), fillcolor="#ffa8a8"),
            name="AAPL-like",
            hoverlabel=dict(font=dict(family="monospace", size=11)),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["dates"], y=_moving_average(d["close"], 10), mode="lines", name="10-day MA",
            line=dict(color="#4263eb", width=2, dash="dot"),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["dates"], y=_moving_average(d["close"], 20), mode="lines", name="20-day MA",
            line=dict(color="#9c36b5", width=2, dash="dash"),
        )
    )
    peak_i = int(np.argmax(d["high"]))
    fig.add_annotation(
        x=d["dates"][peak_i], y=d["high"][peak_i], text=f"Period high ${d['high'][peak_i]:.0f}",
        showarrow=True, arrowhead=2, ay=-40, font=dict(size=11, color="#4263eb"),
    )
    fig.update_layout(
        xaxis_rangeslider_visible=True,
        yaxis_title="Price ($)",
        xaxis=dict(
            rangeslider=dict(thickness=0.08, bgcolor="rgba(66,99,235,0.06)"),
            rangeselector=dict(
                buttons=[
                    dict(count=14, label="2w", step="day", stepmode="backward"),
                    dict(count=30, label="1m", step="day", stepmode="backward"),
                    dict(step="all", label="All"),
                ],
                bgcolor="rgba(66,99,235,0.08)",
            ),
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=100),
    )
    return finalize(fig, "Candlestick — Simulated Tech Stock OHLC", subtitle="Two moving averages, a period-high callout, range slider and quick-range buttons", height=560)


def build_ohlc():
    d = data.ohlc_data()
    fig = go.Figure(
        go.Ohlc(
            x=d["dates"], open=d["open"], high=d["high"], low=d["low"], close=d["close"],
            increasing=dict(line=dict(color="#0fa3b1", width=2)),
            decreasing=dict(line=dict(color="#f18f01", width=2)),
            name="Crude-like",
            tickwidth=0.4,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["dates"], y=_moving_average(d["close"], 7), mode="lines", name="7-day MA",
            line=dict(color="#b8336a", width=2, dash="dot"),
        )
    )
    low_i = int(np.argmin(d["low"]))
    fig.add_annotation(
        x=d["dates"][low_i], y=d["low"][low_i], text=f"Period low ${d['low'][low_i]:.1f}",
        showarrow=True, arrowhead=2, ay=40, font=dict(size=11, color="#f18f01"),
    )
    fig.update_layout(
        xaxis_rangeslider_visible=False,
        yaxis_title="Price ($/bbl)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=100),
    )
    return finalize(fig, "OHLC — Simulated Commodity Price Series", subtitle="Teal/amber tick marks with a 7-day moving average and period-low callout", height=520)


def _moving_average(values, window):
    out = np.full_like(values, np.nan, dtype=float)
    for i in range(window - 1, len(values)):
        out[i] = values[i - window + 1: i + 1].mean()
    return out


CHARTS = [
    dict(id="candlestick", title="Candlestick", category=CATEGORY, trace_type="candlestick",
         build=build_candlestick,
         description="OHLC candlesticks for a simulated tech stock with dual moving averages, a period-high callout, range slider and preset zoom buttons."),
    dict(id="ohlc", title="OHLC", category=CATEGORY, trace_type="ohlc", build=build_ohlc,
         description="Teal/amber OHLC bar chart of a simulated commodity price series with a moving average and period-low callout."),
]
