# Plotly Cloud starts gunicorn without the Procfile's flags. Each worker holds its own
# copy of the ~10M reports (about 300 MB), so run one worker and serve concurrent
# requests with threads that share it.
workers = 1
threads = 4
timeout = 120
preload_app = True
