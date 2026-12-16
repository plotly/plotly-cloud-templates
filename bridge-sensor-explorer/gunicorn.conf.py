# Plotly Cloud starts gunicorn without the Procfile's flags. One worker holds the
# 31.2M samples (~125 MB) and the resampler's cached figures; threads let several
# users zoom at once while sharing that single copy.
workers = 1
threads = 4
timeout = 120
