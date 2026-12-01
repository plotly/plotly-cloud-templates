# Dash Brain Viewer

## About this app


Explore 3D brain surfaces (a human brain atlas, cortical thickness, and a mouse brain), switch colorscales, and drop markers on the surface. Click a marker's label to rename it, or click the marker to remove it.

Preset camera views (left, right, top, bottom, front, back) sit above the 3D view. For the human surfaces, axial, coronal and sagittal MRI slices underneath share a cursor with the 3D brain: click the cortex or any slice to move it. The slices come from the MNI ICBM152 2009a template (`data/mni152_t1_1mm.npz`, exported from nilearn), so no extra dependency is needed.


Original repo: [plotly/dash-brain-surface-viewer](https://github.com/plotly/dash-brain-surface-viewer)


## How to run this app

Requires Python 3.13.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open a browser at http://127.0.0.1:8050

## Deploying to Plotly Cloud

The app exposes `server = app.server` and ships a `Procfile`
(`gunicorn app:server --workers 2 --timeout 120 --preload`). `--preload` parses the
three brain meshes once before the workers fork, so every worker shares them.

## Screenshots

![brain.png](brain.png)

### Credit

- [ACE Lab](https://www.mcgill.ca/bic/research/ace-lab-evans) at McGill for the brain data and inspiration from their excellent brain [Surface Viewer](https://brainbrowser.cbrain.mcgill.ca/surface-viewer#ct)
- [Julia Huntenburg](https://github.com/juhuntenburg) for figuring out how to [read MNI objects in Python](https://github.com/juhuntenburg/laminar_python/blob/master/io_mesh.py)
- MNI ICBM152 2009a nonlinear symmetric template (Fonov et al., NeuroImage 2011), via [nilearn](https://nilearn.github.io)
- [E. Petrisor](https://github.com/empet) for her extensive [exploration in Python with Plotly.js meshes](https://plot.ly/~empet/14767/mesh3d-from-a-stl-file/)

