# Plotly Cloud starts gunicorn without the Procfile's flags, so it would run one sync
# worker with a 30 s timeout: a single idle browser connection then blocks the app until
# the worker is killed (WORKER TIMEOUT in the logs). Threads keep it responsive.
workers = 1
threads = 4
timeout = 120
