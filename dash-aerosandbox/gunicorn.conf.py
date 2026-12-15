# Plotly Cloud starts gunicorn without the Procfile's flags, which leaves one sync
# worker: a slow vortex-lattice solve then blocks every other request. Threads let
# other users' requests run alongside it without loading a second ~500 MB worker.
workers = 1
threads = 4
timeout = 120
