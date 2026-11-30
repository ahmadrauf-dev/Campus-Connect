"""KPI cards and Plotly visualization helpers."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st


def render_kpi_row(items: list[tuple[str, Any, str | None]]) -> None:
    """Render a responsive row of native Streamlit metrics."""
    cols = st.columns(len(items))
    for col, (label, value, delta) in zip(cols, items):
        with col:
            st.metric(label=label, value=value, delta=delta)


def render_bar_chart(
    data: dict[str, int | float],
    title: str,
    x_label: str = "Category",
    y_label: str = "Count",
    color: str = "#2563EB",
) -> None:
    """Render a clean Plotly bar chart from a mapping."""
    if not data:
        st.info(f"No data yet for {title}.")
        return
    df = pd.DataFrame({x_label: list(data.keys()), y_label: list(data.values())})
    fig = px.bar(df, x=x_label, y=y_label, title=title, color_discrete_sequence=[color])
    fig.update_layout(
        margin=dict(l=16, r=16, t=42, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=300,
    )
    st.plotly_chart(fig, use_container_width=True)


def render_horizontal_bar_chart(
    rows: list[tuple[str, int]],
    title: str,
    x_label: str = "Demand Count",
    y_label: str = "Skill",
) -> None:
    """Render a clean horizontal Plotly bar chart for ranked items."""
    if not rows:
        st.info(f"No data yet for {title}.")
        return
    df = pd.DataFrame(rows, columns=[y_label, x_label]).sort_values(x_label, ascending=True)
    fig = px.bar(
        df,
        x=x_label,
        y=y_label,
        orientation="h",
        title=title,
        color_discrete_sequence=["#1E3A8A"],
    )
    fig.update_layout(
        margin=dict(l=16, r=16, t=42, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=320,
    )
    st.plotly_chart(fig, use_container_width=True)
