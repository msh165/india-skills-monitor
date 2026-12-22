"""
Small helpers that turn a pandas DataFrame into a Plotly chart.

Each function returns a plain dict (the chart as JSON). The page template
hands that dict to Plotly.js in the browser, which draws it.
"""

import json

import plotly.graph_objects as go

FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
BLUE = "#2a78d6"      # main series colour
ORANGE = "#eb6834"    # second series (used only when comparing two things)
TEXT = "#52514e"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"

# Light -> dark blue, for heatmaps (low value = light).
BLUE_SCALE = [[0.0, "#cde2fb"], [0.25, "#86b6ef"], [0.5, "#3987e5"], [0.75, "#1c5cab"], [1.0, "#0d366b"]]


def _finish(fig, height):
    """Shared look for every chart, then convert to a JSON-ready dict."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=16, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=13, color=TEXT),
        hoverlabel=dict(font_family=FONT),
        showlegend=False,
        bargap=0.3,
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False)
    return json.loads(fig.to_json())


def ranked_bars(labels, values, value_label="postings", is_percent=False):
    """Horizontal bars, biggest at the top. Used for most rankings."""
    number = "%{x:.1f}%" if is_percent else "%{x:,}"
    fig = go.Figure(go.Bar(
        x=list(values),
        y=list(labels),
        orientation="h",
        marker=dict(color=BLUE, cornerradius=4),
        hovertemplate=f"<b>%{{y}}</b><br>{number} {value_label}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(ticksuffix="%" if is_percent else "")
    return _finish(fig, height=30 * len(labels) + 60)  # keep bars the same thickness


def line_over_time(weeks, values, value_label="postings", is_percent=False, details=None):
    """One line across weeks, e.g. postings per week or a skill's trend.

    `details` is an optional extra hover line per point, e.g. "12 of 340 ads"."""
    number = "%{y:.1f}%" if is_percent else "%{y:,}"
    fig = go.Figure(go.Scatter(
        x=list(weeks),
        customdata=[f"<br>{text}" for text in details] if details is not None else [""] * len(weeks),
        y=list(values),
        mode="lines+markers",
        line=dict(color=BLUE, width=2),
        marker=dict(size=8, color=BLUE),
        hovertemplate=f"<b>Week from %{{x|%d %b %Y}}</b><br>{number} {value_label}%{{customdata}}<extra></extra>",
    ))
    fig.update_xaxes(showgrid=False, tickformat="%d %b")
    if len(weeks) <= 12:
        fig.update_xaxes(tickvals=list(weeks))   # label every week while there is room
    fig.update_yaxes(rangemode="tozero", ticksuffix="%" if is_percent else "")
    fig.update_layout(hovermode="x")
    return _finish(fig, height=300)


def compare_bars(labels, first_values, second_values, first_name, second_name):
    """Two bars per label, e.g. a state's skill demand vs all of India."""
    fig = go.Figure()
    for values, name, colour in [(first_values, first_name, BLUE), (second_values, second_name, ORANGE)]:
        fig.add_trace(go.Bar(
            x=list(values),
            y=list(labels),
            name=name,
            orientation="h",
            marker=dict(color=colour, cornerradius=4),
            hovertemplate=f"<b>%{{y}}</b><br>{name}: %{{x:.1f}}% of postings<extra></extra>",
        ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(ticksuffix="%")
    result = _finish(fig, height=max(260, 44 * len(labels) + 60))
    result["layout"].update(
        showlegend=True,
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom"),
        barmode="group",
        bargroupgap=0.1,
    )
    return result


def heatmap(table):
    """Grid of percentages: rows = skills, columns = states."""
    fig = go.Figure(go.Heatmap(
        z=table.values,
        x=list(table.columns),
        y=list(table.index),
        colorscale=BLUE_SCALE,
        xgap=2,
        ygap=2,
        colorbar=dict(ticksuffix="%", thickness=12, outlinewidth=0),
        hovertemplate="<b>%{y}</b> in %{x}<br>%{z:.1f}% of postings<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, side="top")
    return _finish(fig, height=max(320, 30 * len(table.index) + 80))
