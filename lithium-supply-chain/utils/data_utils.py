import os
from functools import lru_cache

import pandas as pd


def get_spot_data(forecast_version):
    path = f"data/forecast_version/{forecast_version}/dummy_spot_data.csv"
    df = pd.read_csv(path)
    return df


def get_supply_data(forecast_version):
    path = f"data/forecast_version/{forecast_version}/dummy_supply_data.csv"
    df = pd.read_csv(path)
    return df


def get_color_dict():
    path = "data/colors.csv"
    df = pd.read_csv(path)
    color_dict = dict(zip(df.name, df.color))
    return color_dict


def supply_filter_values():
    columns = [
        "Conversion Country",
        "Product",
        "Conversion Region",
        "Conversion Resource SubType",
        "Resource Region",
        "Resource Company",
    ]
    return {key: value for key, value in zip(columns, columns)}


def get_year_dropdown_vals(df):
    columns = df.columns
    years = [col for col in columns if col.isnumeric()]
    return years


def get_node_dropdown_vals(first_node):
    resource_columns = [
        "Resource Region",
        "Resource Country",
        "Resource Company",
        "Resource ID",
    ]
    columns = [
        "Conversion Company",
        "Conversion Country",
        "Product",
        "Conversion Region",
        "Conversion Resource SubType",
        "Conversion ID",
    ]
    if first_node:
        columns = resource_columns + columns
    data = [{"value": value, "label": value} for value in columns]
    return data


def get_filter_dropdown_vals(df, col):
    filters = df[col].unique()
    data = [{"value": filter, "label": filter} for filter in filters]
    return data


def get_top_x_values():
    options = [
        {"label": f"Top {val}", "value": str(val)} for val in range(5, 20, 5)
    ] + [{"label": "View All", "value": "view_all"}]
    return options


def get_forecast_version_values():
    forecast_versions = os.listdir("data/forecast_version")
    forecast_versions = [
        fv for fv in forecast_versions if not fv.startswith(".")
    ]
    dropdown_items = [{"label": fv, "value": fv} for fv in forecast_versions]
    return dropdown_items


def hex2rgb(hex_value):
    h = hex_value.strip("#")
    rgb = tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))
    transparency_level = (0.2,)
    rgb_transparent = rgb + transparency_level
    return f"rgba{rgb_transparent}"


SPOT_MARKET_NODES = ["Spot Market Spod", "Spot Market Lep"]


def get_year_columns(df):
    return [col for col in df.columns if str(col).isnumeric()]


def apply_filters(df, filters):
    """Keep rows matching every non-empty global filter (in sidebar order)."""
    for column, selected in zip(supply_filter_values().values(), filters):
        if selected:
            df = df[df[column].isin(selected)]
    return df


@lru_cache(maxsize=None)
def get_entity_color_slots(forecast_version):
    """{column: {entity: slot}} ranking each column's entities by total
    volume over all years in the unfiltered data (supply + spot for resource
    columns). Only the top len(SERIES_COLORS) get a slot; the rest fall back
    to the neutral "Other" color. Computed once so colors never move when
    filters or the year change."""
    supply = get_supply_data(forecast_version)
    spot = get_spot_data(forecast_version)
    years = get_year_columns(supply)
    supply = supply.assign(_total=supply[years].sum(axis=1))
    spot = spot.assign(_total=spot[get_year_columns(spot)].sum(axis=1))
    slots = {}
    for column in [d["value"] for d in get_node_dropdown_vals(True)]:
        frames = [supply[[column, "_total"]]]
        if column in spot.columns:
            frames.append(spot[[column, "_total"]])
        totals = (
            pd.concat(frames)
            .groupby(column)["_total"]
            .sum()
            .drop(SPOT_MARKET_NODES, errors="ignore")
            .sort_values(ascending=False)
        )
        slots[column] = {entity: i for i, entity in enumerate(totals.index)}
    return slots


def compute_kpis(df, year):
    """Headline numbers for the (already filtered) supply frame."""
    year = str(year)
    years = get_year_columns(df)
    total = float(df[year].sum())
    idx = years.index(year)
    prev = float(df[years[idx - 1]].sum()) if idx > 0 else None
    yoy = (total / prev - 1) if prev else None
    first, last = float(df[years[0]].sum()), float(df[years[-1]].sum())
    span = len(years) - 1
    cagr = (last / first) ** (1 / span) - 1 if first > 0 and span else None

    is_spot = df["Resource Company"].isin(SPOT_MARKET_NODES)
    spot_share = float(df.loc[is_spot, year].sum()) / total if total else None

    by_country = (
        df.loc[~is_spot].groupby("Resource Country")[year].sum().sort_values()
    )
    top_country = by_country.index[-1] if len(by_country) else None
    mine_total = float(by_country.sum())
    top_country_share = (
        float(by_country.iloc[-1]) / mine_total
        if mine_total and top_country
        else None
    )
    active = df[df[year] > 0]
    return {
        "total": total,
        "yoy": yoy,
        "prev_year": years[idx - 1] if idx > 0 else None,
        "cagr": cagr,
        "cagr_span": f"{years[0]}–{years[-1]}",
        "spot_share": spot_share,
        "top_country": top_country,
        "top_country_share": top_country_share,
        "converters": active["Conversion Company"].nunique(),
        "mines": active.loc[
            ~active["Resource ID"].isin(SPOT_MARKET_NODES), "Resource ID"
        ].nunique(),
    }
