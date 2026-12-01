import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from constants import (
    BRAND,
    BRAND_SOFT,
    CARD_BORDER,
    GRID,
    OTHER_COLOR,
    SERIES_COLORS,
    SPOT_COLOR,
    TEXT,
    TEXT_MUTED,
    UNITS,
)
from utils import data_utils
from typing import Tuple

DEFAULT_FORECAST_VERSION = data_utils.get_forecast_version_values()[0]["value"]

pio.templates["app_theme"] = go.layout.Template(
    layout=go.Layout(
        font=dict(family="Inter, system-ui, sans-serif", color=TEXT, size=12),
        paper_bgcolor="rgba(0, 0, 0, 0)",
        plot_bgcolor="rgba(0, 0, 0, 0)",
        margin=dict(t=40, l=20, r=20, b=20),
        hoverlabel=dict(
            bgcolor="white",
            bordercolor=CARD_BORDER,
            font=dict(family="Inter, system-ui, sans-serif", color=TEXT, size=12),
        ),
    )
)
pio.templates.default = "app_theme"


def add_spot_market_links_for_node(
    spot_market_node: str,
    link_mappings: dict,
    col: str,
    spod_data: pd.DataFrame,
    year: str,
    links: list,
):
    """
    This function is a helper function to add_spot_market_links. This loops through the
    spot data (either Spod or Lep data) to create each link.
    """
    # check in case spod market is not a value in the currently selected nodes/filters
    if spot_market_node in link_mappings[col].keys():
        # looping through the spod-df
        for node_value, link_weight in zip(spod_data[col], spod_data[year]):
            links.append(
                (
                    (
                        link_mappings[col].get(
                            node_value, link_mappings[col].get("Other")
                        ),
                        link_mappings[col][spot_market_node],
                    ),
                    link_weight,
                )
            )
    return links


def add_spot_market_links(
    links: list,
    link_mappings: dict,
    columns: list,
    spot_df: pd.DataFrame,
    year: str,
):
    """
    This function handles the Spot Market links. It aggregates the data in the spot market df
    (seperating spod nodes from lep nodes) and creates a link from this aggregation to
    the appropriate Spot Node.
    """
    spod_str = "Spot Market Spod"
    lep_str = "Spot Market Lep"
    for col in columns:
        if col.startswith("Resource"):
            if "Offtake Owner" in spot_df.columns:
                spod_data = spot_df.loc[spot_df["Offtake Owner"] == spod_str]
                lep_data = spot_df.loc[spot_df["Offtake Owner"] == lep_str]
                # creating 2 dfs: one with spod data and one with lep data, grouped by each node type
                # to link to the spot market node
                spod_data = spod_data.groupby([col], as_index=False)[year].sum()
                lep_data = lep_data.groupby([col], as_index=False)[year].sum()

                add_spot_market_links_for_node(
                    spod_str,
                    link_mappings,
                    col,
                    spod_data,
                    year,
                    links,
                )
                add_spot_market_links_for_node(
                    lep_str,
                    link_mappings,
                    col,
                    lep_data,
                    year,
                    links,
                )


def get_top_values(
    columns: list,
    df: pd.DataFrame,
    year: str,
    spot_df: pd.DataFrame,
    view_top,
) -> list:
    """
    This function keeps the top_x nodes of each columns in the sankey diagram.
    The top_x value is selected from the dropdown in the app.
    The nodes not in the top_x are aggregated into one "Other" category.
    Params:
        columns: list of selected "nodes" in the app, they actally represent columns in the dataframe
        df: the supply dataframe
        year: the selected year from the year dropdown (as a string)
        spot_df: the the spot market dataframe
        view_top: number of nodes to be shown per columns (5,10, 15 or all)
    Returns:
        column_values: a list of lists, each of these is a list of nodes for each selected column
    """
    column_values = []
    spot_market_nodes = ["Spot Market Spod", "Spot Market Lep"]
    if view_top == "view_all":
        view_top = df.shape[0]
    for col in columns:
        # We need to add the resource cols from spod-market-df to the supply-df so we can create
        # the links (this is because some nodes from spot-market-df are not in the supply-df)
        if col.startswith("Resource"):
            # get all Resource nodes from the supply and spod dataframe
            all_resource_nodes = pd.concat(
                [df[[col, year]], spot_df[[col, year]]], ignore_index=True
            )
            # group by year and sort in descending order
            grouped_resource_nodes = (
                all_resource_nodes.groupby([col], as_index=False)
                .sum()
                .sort_values(by=year, ascending=False)
            )
            # remove spot market nodes from the dataframe so they don't get removed if they don't
            # appear in the top_x (as these should always be present)
            grouped_resource_nodes = grouped_resource_nodes[
                ~grouped_resource_nodes[col].isin(spot_market_nodes)
            ]
            # keep top_x values only and add back the spot market nodes
            top_x_resource_nodes = (
                list(grouped_resource_nodes.head(view_top)[col])
                + spot_market_nodes
            )
            # replacing all nodes NOT in the top_x with the "Other" keyword
            all_resource_nodes.loc[
                ~all_resource_nodes[col].isin(top_x_resource_nodes), col
            ] = "Other"
            column_values.append(all_resource_nodes[col])
        else:
            # Same logic as above but without the spod market nodes
            all_nodes = df[[col, year]].copy()
            grouped_nodes = (
                all_nodes.groupby([col], as_index=False)
                .sum()
                .sort_values(by=year, ascending=False)
            )
            top_x_nodes = list(grouped_nodes.head(view_top)[col])
            all_nodes.loc[~all_nodes[col].isin(top_x_nodes), col] = "Other"
            column_values.append(all_nodes[col])
    return column_values


def generate_sankey_data(
    columns: list,
    df: pd.DataFrame,
    year: int,
    spot_df: pd.DataFrame,
    view_top,
) -> Tuple[list, list, list, list, list, list]:
    """
    This function creates the data required to generate the sankey diragram.
    Params:
        columns: list of selected "nodes" in the app, they actally represent columns in the dataframe
        df: the supply dataframe
        year: the selected year from the year dropdown
        spot_df: the the spot market dataframe

    Returns:
        labels: labels that get assigned to each node
        sources: a list of nubmers, each number represents a node in the sankey.
        targets: a list of nubmers, same as above. The link is created between the source and target by using the numbers placed as the same index in the list.
        values: the weight of each link.
        colors: a list of the color to be used for each link
    """
    df = df.fillna("(No Value)")
    year = str(year)
    # list of dfs that contain a list of nodes for each selected column

    column_values = get_top_values(columns, df, year, spot_df, view_top)

    # list of all unique nodes in all of the columns
    labels = sum(
        [list(node_values.unique()) for node_values in column_values], []
    )
    # list of empty dicts (one per column) to create a numerical mapping
    link_mappings = {}
    for col in columns:
        link_mappings[col] = {}

    # assigning a number to each unique node, repeating for each column. Numbers must be
    # continuous from column to column
    i = 0
    for col, nodes in zip(columns, column_values):
        for node in nodes.unique():
            link_mappings[col][node] = i
            i = i + 1

    source_nodes = column_values[: len(columns) - 1]
    target_nodes = column_values[1:]
    source_cols = columns[: len(columns) - 1]
    target_cols = columns[1:]
    links = []
    # Create links (tuples) between source and target nodes, and their respective weight and color, by using the list of mappings
    # Note: resource columns will be longer than other columns becasue spot nodes were added. By default, the loop
    # will operate on the shortest column. This is what we want since the extra nodes from the resource colums come from the
    # spot-df and those links will be added afterwards.
    for source, target, source_col, target_col in zip(
        source_nodes, target_nodes, source_cols, target_cols
    ):
        for val1, val2, link_weight in zip(source, target, df[year]):
            links.append(
                (
                    (
                        link_mappings[source_col][val1],
                        link_mappings[target_col][val2],
                    ),
                    link_weight,
                )
            )
    # adding spot market links to current links
    add_spot_market_links(links, link_mappings, columns, spot_df, year)
    df_links = pd.DataFrame(links, columns=["link", "weight"])
    df_links = df_links.groupby(by=["link"], as_index=False).agg(
        {"weight": "sum"}
    )
    sources = [val[0] for val in df_links["link"]]
    targets = [val[1] for val in df_links["link"]]
    values = df_links["weight"].tolist()
    node_colors = [
        node_color(col, node)
        for col in columns
        for node in link_mappings[col].keys()
    ]
    # links inherit their source node's hue, translucent so overlaps read
    link_colors = [hex_to_rgba(node_colors[src], 0.32) for src in sources]
    return labels, sources, targets, values, link_colors, node_colors


def node_color(column, node):
    if node in data_utils.SPOT_MARKET_NODES:
        return SPOT_COLOR
    slot = (
        data_utils.get_entity_color_slots(DEFAULT_FORECAST_VERSION)
        .get(column, {})
        .get(node)
    )
    if slot is None or slot >= len(SERIES_COLORS):
        return OTHER_COLOR
    return SERIES_COLORS[slot]


def hex_to_rgba(hex_value, alpha):
    h = hex_value.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


def fmt_volume(value):
    return f"{value:,.1f} {UNITS}"


def generate_sankey(nodes, df, year, spot_df, view_top):
    (
        labels,
        sources,
        targets,
        values,
        link_colors,
        node_colors,
    ) = generate_sankey_data(nodes, df, year, spot_df, view_top)
    node_columns = [
        col
        for col, values_in_col in zip(
            nodes,
            [
                pd.unique(v)
                for v in get_top_values(
                    nodes, df.fillna("(No Value)"), str(year), spot_df, view_top
                )
            ],
        )
        for _ in values_in_col
    ]
    fig = go.Figure(
        data=[
            go.Sankey(
                arrangement="snap",
                valueformat=",.1f",
                valuesuffix=f" {UNITS}",
                node=dict(
                    pad=14,
                    thickness=14,
                    line=dict(width=0),
                    label=labels if len(labels) < 50 else [],
                    customdata=[
                        f"<b>{label}</b><br><span style='color:{TEXT_MUTED}'>{col}</span>"
                        for label, col in zip(labels, node_columns)
                    ],
                    hovertemplate="%{customdata}<br>%{value}<extra></extra>",
                    color=node_colors,
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    customdata=[
                        f"<b>{labels[s]}</b> → <b>{labels[t]}</b>"
                        for s, t in zip(sources, targets)
                    ],
                    hovertemplate="%{customdata}<br>%{value}<extra></extra>",
                    color=link_colors,
                ),
                textfont=dict(size=12, color=TEXT),
            )
        ],
    )
    # Column headers above each stage of the flow
    for i, node in enumerate(nodes):
        if i == 0:
            xanchor = "left"
        elif i == len(nodes) - 1:
            xanchor = "right"
        else:
            xanchor = "center"

        fig.add_annotation(
            text=node.upper(),
            xref="paper",
            yref="paper",
            xanchor=xanchor,
            x=i / (len(nodes) - 1) if len(nodes) > 1 else 0,
            y=1.0,
            yanchor="bottom",
            yshift=6,
            font=dict(size=11, color=TEXT_MUTED),
            showarrow=False,
        )
    fig.update_layout(margin=dict(t=28, l=4, r=4, b=4))
    return fig


def _small_chart_layout(fig):
    fig.update_layout(
        margin=dict(t=8, l=8, r=8, b=8),
        showlegend=False,
        bargap=0.28,
        xaxis=dict(automargin=True, showgrid=False, ticks="", linecolor=GRID, tickfont=dict(color=TEXT_MUTED)),
        yaxis=dict(
            automargin=True,
            gridcolor=GRID,
            zeroline=False,
            ticks="",
            tickfont=dict(color=TEXT_MUTED),
        ),
    )
    return fig


def generate_trend(df, year):
    """Total supply per forecast year; the selected year is highlighted."""
    years = data_utils.get_year_columns(df)
    totals = [float(df[y].sum()) for y in years]
    fig = go.Figure(
        go.Bar(
            x=years,
            y=totals,
            marker=dict(
                color=[BRAND if y == str(year) else BRAND_SOFT for y in years],
                cornerradius=4,
            ),
            hovertemplate="<b>%{x}</b><br>%{y:,.1f} " + UNITS + "<extra></extra>",
        )
    )
    _small_chart_layout(fig)
    fig.update_yaxes(title=dict(text=UNITS, font=dict(size=11, color=TEXT_MUTED)))
    fig.update_xaxes(type="category")
    return fig


def generate_breakdown(df, year, column, top=6):
    """Horizontal bars: share of the selected year's supply by `column`."""
    year = str(year)
    grouped = df.groupby(column)[year].sum().sort_values(ascending=False)
    grouped = grouped[grouped > 0]
    if len(grouped) > top:
        grouped = pd.concat(
            [grouped.head(top), pd.Series({"Other": grouped.iloc[top:].sum()})]
        )
    total = grouped.sum() or 1
    grouped = grouped.iloc[::-1]
    fig = go.Figure(
        go.Bar(
            x=grouped.values,
            y=grouped.index,
            orientation="h",
            marker=dict(
                color=[node_color(column, n) for n in grouped.index],
                cornerradius=4,
            ),
            text=[f"{v / total:.0%}" for v in grouped.values],
            textposition="outside",
            textfont=dict(color=TEXT_MUTED, size=11),
            cliponaxis=False,
            customdata=[v / total for v in grouped.values],
            hovertemplate="<b>%{y}</b><br>%{x:,.1f} "
            + UNITS
            + " · %{customdata:.1%}<extra></extra>",
        )
    )
    _small_chart_layout(fig)
    # Size the label gutter from the longest category: Plotly's automargin
    # measures before the web font loads and clips long names otherwise.
    longest = max((len(str(n)) for n in grouped.index), default=0)
    fig.update_layout(
        bargap=0.35, margin=dict(t=4, l=int(longest * 6.3) + 18, r=36, b=4)
    )
    fig.update_xaxes(
        showgrid=False, zeroline=False, showticklabels=False, showline=False
    )
    fig.update_yaxes(
        automargin=False,
        showgrid=False,
        ticksuffix="  ", tickfont=dict(color=TEXT, size=12)
    )
    return fig
