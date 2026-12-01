"""
Copy shared_components/why_plotly.py into every app folder.

Plotly Cloud deploys each app folder on its own, so each app carries its own copy.
Edit shared_components/why_plotly.py, then run from the repo root:

    python shared_components/sync.py          # update every app's copy
    python shared_components/sync.py --check  # exit 1 if any copy is out of date
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "shared_components" / "why_plotly.py"


def main():
    check = "--check" in sys.argv
    source = SOURCE.read_text()
    stale = []
    for app in sorted(ROOT.glob("*/app.py")):
        target = app.parent / "why_plotly.py"
        if target.exists() and target.read_text() == source:
            continue
        stale.append(app.parent.name)
        if not check:
            target.write_text(source)
        if "add_why_plotly" not in app.read_text():
            print(f"warning: {app.parent.name}/app.py does not call add_why_plotly()")
    print(f"{len(stale)} {'out of date' if check else 'updated'}: {', '.join(stale) or '-'}")
    sys.exit(1 if check and stale else 0)


if __name__ == "__main__":
    main()
