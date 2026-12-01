import time
from datetime import date, timedelta

import dash_ag_grid as dag
import dash_mantine_components as dmc
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, callback, ctx, dcc, html, no_update
from why_plotly import add_why_plotly, header_buttons

from events_data import get_events, source

# Palette (keep in sync with assets/styles.css)
LEAF = "#7bb36e"
CORAL = "#e74c3c"
EMBER = "#f08e4c"
INK_BLUE = "#10559a"

THEME = {
    "fontFamily": "'Plus Jakarta Sans', system-ui, sans-serif",
    "headings": {"fontFamily": "'Plus Jakarta Sans', system-ui, sans-serif"},
    "primaryColor": "ember",
    "defaultRadius": "md",
    "colors": {
        "ember": ["#fff4ec", "#ffe6d5", "#fbcaa8", "#f7ac78", "#f39a5d", "#f08e4c", "#e0773a", "#c4622c", "#a14f23", "#7d3d1b"],
        "leaf": ["#f1f7ee", "#e1eedb", "#c3deb5", "#a4cd8e", "#8cc078", "#7bb36e", "#669c5b", "#52824a", "#3f6739", "#2c4b29"],
    },
}

MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
PERIODS = [
    {"label": "À venir", "value": "upcoming"},
    {"label": "7 jours", "value": "week"},
    {"label": "30 jours", "value": "month"},
    {"label": "Dates", "value": "custom"},
]

app = Dash(
    __name__,
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap"
    ],
)
server = app.server
app.title = "Montreal Events"
app.index_string = """
<!DOCTYPE html>
<html>
  <head>
    {%metas%}
    <title>Montreal Events</title>
    <meta name="title" content="Montreal Events" />
    <meta name="description" content="Discover and explore public events happening in Montreal with interactive maps and filtering." />

    <meta property="og:type" content="website" />
    <meta property="og:url" content="https://evenements-de-montreal.plotly.app/" />
    <meta property="og:title" content="Montreal Events" />
    <meta property="og:description" content="Discover and explore public events happening in Montreal with interactive maps and filtering." />
    <meta property="og:image" content="https://evenements-de-montreal.plotly.app/assets/thumbnail.png" />

    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:url" content="https://evenements-de-montreal.plotly.app/" />
    <meta name="twitter:title" content="Montreal Events" />
    <meta name="twitter:description" content="Discover and explore public events happening in Montreal with interactive maps and filtering." />
    <meta name="twitter:image" content="https://evenements-de-montreal.plotly.app/assets/thumbnail.png" />

    {%favicon%}
    {%css%}
  </head>
  <body>
    {%app_entry%}
    <footer>
      {%config%}
      {%scripts%}
      {%renderer%}
    </footer>
  </body>
</html>
"""


# ----------------------------------------------------------------------------- data helpers

def events():
    """Events with a stable row id and a readable French date range."""
    df = get_events().reset_index(drop=True).copy()
    df["id"] = df.index.astype(str)
    df["quand"] = [date_range(a, b) for a, b in zip(df["date_debut"], df["date_fin"])]
    return df


def fr_date(iso, year=True):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    return f"{d.day} {MONTHS_FR[d.month - 1]}" + (f" {d.year}" if year else "")


def date_range(start, end):
    if str(start)[:10] == str(end)[:10]:
        return fr_date(start)
    same_year = str(start)[:4] == str(end)[:4]
    return f"{fr_date(start, year=not same_year)} – {fr_date(end)}"


def fr_int(n):
    return f"{n:,}".replace(",", " ")


def window(period, custom):
    """(start, end) ISO dates for the chosen period; None means open-ended."""
    today = date.today()
    if period == "week":
        return today.isoformat(), (today + timedelta(days=7)).isoformat()
    if period == "month":
        return today.isoformat(), (today + timedelta(days=30)).isoformat()
    if period == "custom" and custom and custom[0]:
        return str(custom[0])[:10], str(custom[1])[:10] if len(custom) > 1 and custom[1] else None
    if period == "custom":
        return None, None
    return today.isoformat(), None


def filtered(period, custom, types, places, boroughs, free_only):
    df = events()
    start, end = window(period, custom)
    # An event is in the window if it is still running on the start date and has begun by the end date.
    if start:
        df = df[df["date_fin"] >= start]
    if end:
        df = df[df["date_debut"] <= end]
    if types:
        df = df[df["type_evenement"].isin(types)]
    if places:
        df = df[df["emplacement"].isin(places)]
    if boroughs:
        df = df[df["arrondissement"].isin(boroughs)]
    if free_only:
        df = df[df["cout"] == "Gratuit"]
    return df.sort_values(["date_debut", "titre"])


def options(col):
    return sorted(get_events()[col].dropna().unique())


# ----------------------------------------------------------------------------- figures

def loc_key(lat, lon):
    return f"{lat:.6f},{lon:.6f}"


def venue_name(group):
    for col in ("titre_adresse", "adresse_principale"):
        names = group[col].dropna()
        names = names[names.astype(str) != "nan"]
        if len(names):
            return str(names.iloc[0])
    return str(group["arrondissement"].iloc[0])


def locations(df):
    """One row per map location (many events share a venue), with its event count."""
    pts = df.dropna(subset=["lat", "long"]).copy()
    pts["loc"] = [loc_key(a, b) for a, b in zip(pts["lat"], pts["long"])]
    rows = []
    for key, g in pts.groupby("loc", sort=False):
        titles = "<br>".join("· " + t[:60] for t in g["titre"].head(3))
        more = f"<br>… et {len(g) - 3} autres" if len(g) > 3 else ""
        rows.append(dict(loc=key, lat=g["lat"].iloc[0], long=g["long"].iloc[0], n=len(g), first=g["id"].iloc[0],
                         venue=venue_name(g), titles=titles + more))
    return pd.DataFrame(rows, columns=["loc", "lat", "long", "n", "first", "venue", "titles"])


def map_figure(df, selected=None, venue=None):
    locs = locations(df)
    events_df = df.set_index("id")
    focus = None
    if selected is not None and selected in events_df.index and pd.notna(events_df.loc[selected, "lat"]):
        focus = loc_key(events_df.loc[selected, "lat"], events_df.loc[selected, "long"])
    elif venue:
        focus = venue
    fig = go.Figure()
    hit = locs[locs["loc"] == focus]
    if len(hit):  # halo drawn underneath the focused location
        fig.add_trace(go.Scattermap(lat=hit["lat"], lon=hit["long"], mode="markers", hoverinfo="skip",
                                    marker=dict(size=float(min(14 + 6 * hit["n"].iloc[0] ** 0.5, 50)) + 14,
                                                color=INK_BLUE, opacity=0.35)))
    fig.add_trace(go.Scattermap(
        lat=locs["lat"], lon=locs["long"], mode="markers",
        marker=dict(
            size=[min(10 + 4 * n ** 0.5, 40) for n in locs["n"]],
            color=[LEAF if n == 1 else EMBER if n < 20 else CORAL for n in locs["n"]],
            opacity=0.88,
        ),
        customdata=list(zip(locs["loc"], locs["n"], locs["first"])),
        text=locs["venue"],
        hovertext=locs["titles"],
        hovertemplate="<b>%{text}</b> · %{customdata[1]} événement(s)<br>%{hovertext}<extra></extra>",
    ))
    center = dict(lat=float(hit["lat"].iloc[0]), lon=float(hit["long"].iloc[0])) if len(hit) else dict(lat=45.53, lon=-73.65)
    fig.update_layout(
        map=dict(style="carto-positron", center=center, zoom=13 if len(hit) else 9.6),
        margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
        hoverlabel=dict(bgcolor="white", bordercolor="#e8e2cc", font=dict(family="Plus Jakarta Sans", color="#1f2a24")),
        uirevision=focus or "map",
    )
    return fig


# ----------------------------------------------------------------------------- layout

def stat(id_, label, accent):
    return html.Div(
        [html.Div(label, className="stat-label"), html.Div(id=id_, className="stat-value")],
        className=f"stat stat-{accent}",
    )


def field(label, child):
    return html.Div([html.Div(label, className="field-label"), child], className="field")


sidebar = html.Aside(
    [
        html.Div([html.H2("Filtres"),
                  dmc.Button("Réinitialiser", id="reset", variant="subtle", color="gray", size="compact-xs")],
                 className="sidebar-head"),
        field("Quand", dmc.Stack([
            dmc.SegmentedControl(id="period", data=PERIODS, value="upcoming", fullWidth=True, size="xs",
                                 radius="md", color="ember"),
            html.Div(dmc.DatePickerInput(id="custom-dates", type="range", placeholder="Choisir des dates",
                                         valueFormat="D MMM YYYY", clearable=True, radius="md"),
                     id="custom-wrap", style={"display": "none"}),
        ], gap=8)),
        field("Type d'événement", dmc.MultiSelect(id="types", data=options("type_evenement"), placeholder="Tous les types",
                                                  searchable=True, clearable=True, radius="md", maxDropdownHeight=320)),
        field("Arrondissement", dmc.MultiSelect(id="boroughs", data=options("arrondissement"),
                                                placeholder="Tous les arrondissements", searchable=True, clearable=True,
                                                radius="md", maxDropdownHeight=320)),
        field("Lieu", dmc.ChipGroup(
            dmc.Group([dmc.Chip(p, value=p, size="xs", color="leaf", variant="light") for p in options("emplacement")],
                      gap=6),
            id="places", multiple=True, value=[],
        )),
        dmc.Switch(id="free-only", label="Gratuit seulement", color="leaf", size="sm"),
    ],
    className="panel sidebar",
)

grid = dag.AgGrid(
    id="grid",
    columnDefs=[
        {"field": "titre", "headerName": "Événement", "flex": 2, "minWidth": 220, "wrapText": True, "autoHeight": True,
         "cellClass": "cell-title"},
        {"field": "quand", "headerName": "Quand", "minWidth": 140, "flex": 1, "wrapText": True, "autoHeight": True,
         "cellClass": "cell-wrap"},
        {"field": "type_evenement", "headerName": "Type", "minWidth": 120, "flex": 1, "wrapText": True,
         "autoHeight": True, "cellClass": "cell-wrap cell-muted"},
        {"field": "arrondissement", "headerName": "Arrondissement", "minWidth": 150, "flex": 1, "wrapText": True,
         "autoHeight": True, "cellClass": "cell-wrap cell-muted"},
    ],
    rowData=[],
    getRowId="params.data.id",
    defaultColDef={"sortable": True, "resizable": True},
    dashGridOptions={"rowSelection": "single", "pagination": True, "paginationPageSize": 25,
                     "paginationPageSizeSelector": False, "suppressCellFocus": True, "headerHeight": 40,
                     "localeText": {"noRowsToShow": "Aucun événement ne correspond à ces filtres"}},
    className="ag-theme-quartz events-grid",
    style={"height": "100%"},
)

app.layout = dmc.MantineProvider(
    html.Div(
        [
            dcc.Store(id="selected"),
            dcc.Store(id="venue"),
            html.Header(
                [
                    html.Div(
                        [
                            html.Div("MTL", className="brand-mark"),
                            html.Div([html.H1("Événements de Montréal"),
                                      html.P("Les événements publics de la Ville, sur une carte.")]),
                        ],
                        className="brand",
                    ),
                    html.Div(header_buttons("montreal-events", className="topbar-btn"), className="topbar-actions"),
                ],
                className="topbar",
            ),
            html.Div(
                [
                    sidebar,
                    html.Main(
                        [
                            html.Div(
                                [
                                    stat("stat-count", "Événements", "butter"),
                                    stat("stat-free", "Gratuits", "apricot"),
                                    stat("stat-types", "Types", "ember"),
                                    stat("stat-boroughs", "Arrondissements", "coral"),
                                ],
                                className="stats",
                            ),
                            html.Div(
                                [
                                    html.Section(
                                        [
                                            html.Div([html.H2("Carte"), html.Span("Taille = nombre d'événements · cliquez un lieu")],
                                                     className="panel-head"),
                                            dcc.Graph(id="map", config={"displayModeBar": False, "scrollZoom": True},
                                                      className="map"),
                                        ],
                                        className="panel map-panel",
                                    ),
                                    html.Section(
                                        [
                                            html.Div([html.H2("Liste"),
                                                      html.Div([
                                                          html.Button(id="venue-clear", n_clicks=0, className="venue-chip",
                                                                      style={"display": "none"}),
                                                          html.Span(id="list-hint"),
                                                      ], className="list-meta")],
                                                     className="panel-head"),
                                            html.Div(grid, className="grid-wrap"),
                                        ],
                                        className="panel list-panel",
                                    ),
                                ],
                                className="content",
                            ),
                            html.P(
                                [
                                    "Source : ",
                                    html.A("Données ouvertes de la Ville de Montréal",
                                           href="https://donnees.montreal.ca/dataset/evenements-publics", target="_blank"),
                                    " · Événements publics · ",
                                    html.Span(id="data-source"),
                                ],
                                className="footnote",
                            ),
                        ],
                        className="main",
                    ),
                ],
                className="layout",
            ),
            dmc.Drawer(id="detail", position="right", size=440, padding="lg", opened=False,
                       title=html.Span("Détail de l'événement", className="drawer-title"), zIndex=1500),
        ],
        className="page",
    ),
    theme=THEME,
    forceColorScheme="light",
)
add_why_plotly(app, "montreal-events", floating=False)


# ----------------------------------------------------------------------------- callbacks

@callback(Output("custom-wrap", "style"), Input("period", "value"))
def toggle_custom(period):
    return {"display": "block"} if period == "custom" else {"display": "none"}


@callback(
    Output("period", "value"), Output("custom-dates", "value"), Output("types", "value"),
    Output("boroughs", "value"), Output("places", "value"), Output("free-only", "checked"),
    Input("reset", "n_clicks"), prevent_initial_call=True,
)
def reset(_):
    return "upcoming", None, [], [], [], False


@callback(
    Output("grid", "rowData"), Output("map", "figure"),
    Output("stat-count", "children"), Output("stat-free", "children"),
    Output("stat-types", "children"), Output("stat-boroughs", "children"),
    Output("list-hint", "children"), Output("data-source", "children"),
    Output("venue-clear", "children"), Output("venue-clear", "style"),
    Input("period", "value"), Input("custom-dates", "value"), Input("types", "value"),
    Input("places", "value"), Input("boroughs", "value"), Input("free-only", "checked"),
    Input("selected", "data"), Input("venue", "data"),
)
def update(period, custom, types, places, boroughs, free_only, selected, venue):
    df = filtered(period, custom, types, places, boroughs, free_only)
    listed = df
    chip, chip_style = "", {"display": "none"}
    if venue:
        at = [loc_key(a, b) == venue if pd.notna(a) else False for a, b in zip(df["lat"], df["long"])]
        listed = df[at]
        name = venue_name(listed) if len(listed) else "Lieu"
        chip, chip_style = [html.Span(name, className="venue-name"), html.Span("×", className="venue-x")], {}
    rows = listed[["id", "titre", "quand", "type_evenement", "arrondissement"]].to_dict("records")
    no_place = int(listed["lat"].isna().sum())
    hint = f"{fr_int(len(listed))} résultats" + (f" · {fr_int(no_place)} sans lieu sur la carte" if no_place else "")
    return (
        no_update if set(ctx.triggered_prop_ids) == {"selected.data"} else rows,  # opening an event keeps the list
        map_figure(df, (selected or {}).get("id"), venue),
        fr_int(len(df)), fr_int(int((df["cout"] == "Gratuit").sum())),
        df["type_evenement"].nunique(), df["arrondissement"].nunique(),
        hint, "données à jour" if source() == "live" else "copie locale",
        chip, chip_style,
    )


@callback(
    Output("selected", "data"), Output("venue", "data"),
    Input("grid", "cellClicked"), Input("map", "clickData"), Input("venue-clear", "n_clicks"),
    prevent_initial_call=True,
)
def select(cell, click, _clear):
    # Selections carry a timestamp so clicking the same event again reopens the panel.
    if ctx.triggered_id == "venue-clear":
        return None, None
    if ctx.triggered_id == "map":
        pts = (click or {}).get("points") or []
        cd = pts[0].get("customdata") if pts else None
        if not cd or not isinstance(cd, list):
            return no_update, no_update  # the highlight halo
        loc, n, first = cd
        if n == 1:
            return {"id": first, "t": time.time()}, no_update
        return None, loc  # several events here: list them
    if cell and cell.get("rowId") is not None:
        return {"id": cell["rowId"], "t": time.time()}, no_update
    return no_update, no_update


def badge(text, color):
    return dmc.Badge(text, color=color, variant="light", radius="sm", size="md")


@callback(
    Output("detail", "opened"), Output("detail", "children"),
    Input("selected", "data"), prevent_initial_call=True,
)
def detail(selected):
    df = events()
    match = df[df["id"] == (selected or {}).get("id")]
    if match.empty:
        return False, no_update
    e = match.iloc[0]
    address = ", ".join(str(v) for v in [e["titre_adresse"], e["adresse_principale"], e["code_postal"]]
                        if pd.notna(v) and str(v) != "nan")
    return True, html.Div(
        [
            html.Div(e["type_evenement"], className="detail-kicker"),
            html.H3(e["titre"], className="detail-title"),
            dmc.Group([badge(e["cout"], "leaf" if e["cout"] == "Gratuit" else "ember"),
                       badge(e["inscription"], "yellow"), badge(e["emplacement"], "gray")], gap=6),
            html.Div(
                [
                    html.Div([html.Span("Quand", className="detail-label"), html.Span(e["quand"])]),
                    html.Div([html.Span("Où", className="detail-label"),
                              html.Span(address or e["arrondissement"])]),
                    html.Div([html.Span("Arrondissement", className="detail-label"), html.Span(e["arrondissement"])]),
                    html.Div([html.Span("Public", className="detail-label"), html.Span(e["public_cible"])]),
                ],
                className="detail-facts",
            ),
            html.P(e["description"], className="detail-desc"),
            html.A("Voir l'événement sur montreal.ca →", href=e["url_fiche"], target="_blank", rel="noopener",
                   className="detail-cta"),
        ],
        className="detail",
    )


if __name__ == "__main__":
    app.run(debug=True, port=8050)
