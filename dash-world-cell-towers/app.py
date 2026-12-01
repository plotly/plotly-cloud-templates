import dash

from dash_opencellid import callbacks, data  # noqa: F401 (registers the callbacks)
from dash_opencellid.layout import layout
from why_plotly import add_why_plotly

# Download (if needed) and load the dataset in the background so that the server can
# start answering requests right away
data.start_loading()

app = dash.Dash(
    __name__,
    title="World Cell Towers",
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"
    ],
)
app.layout = layout
add_why_plotly(app, "dash-world-cell-towers", floating=False)
server = app.server

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
