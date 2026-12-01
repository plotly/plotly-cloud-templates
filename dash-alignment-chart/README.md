# Alignment Chart

View multiple sequence alignments of genomic or proteomic sequences with the
[Dash Bio](https://dash.plotly.com/dash-bio) `AlignmentChart` component.

## Features

- **Sample datasets**: Three bundled FASTA files (in `data/`): ferredoxins, plus p53 before and after alignment
- **File upload**: Drop in your own FASTA alignment, with a clear error if the file can't be parsed
- **Summary tiles**: Sequence count, alignment length, gap content and fully identical columns, computed in `alignment.py`
- **Customization**: Colorscales, overview (heatmap/slider), consensus, conservation and gap bars, gap color, labels and IDs, with one-click reset
- **Inspector**: Hover or click a residue to see its sequence, organism and the residue composition of that column

## Run Locally

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050.

## Publish to Plotly Cloud

Upload all files in this folder to [Plotly Cloud](https://cloud.plotly.com).
The app exposes `server` in `app.py` for gunicorn (`gunicorn app:server`).
