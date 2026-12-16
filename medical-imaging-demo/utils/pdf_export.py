import base64
import io
import re
from datetime import datetime

from PIL import Image as PILImage, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas
from PyPDF2 import PdfWriter, PdfReader


IMG_SIZE = 512  # X-ray viewer coordinate space (see components/imaging.py)
_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:e-?\d+)?")


def _xray_source_image(xray_figure) -> PILImage.Image:
    """The X-ray shown in the viewer, with its current window/level/invert."""
    try:
        source = xray_figure["layout"]["images"][0]["source"]
        data = base64.b64decode(source.split(",", 1)[1])
        return PILImage.open(io.BytesIO(data)).convert("RGB")
    except Exception:
        return PILImage.new("RGB", (IMG_SIZE, IMG_SIZE), (60, 60, 60))


def _rgb(color: str) -> tuple:
    h = (color or "").lstrip("#")
    if len(h) == 6:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (30, 58, 138)


def render_xray_png(xray_figure, annotations: list, scale: int = 2) -> bytes:
    """Draw the X-ray and its annotations with Pillow.

    Replaces Plotly image export (kaleido), which needs a Chrome install that
    the hosting container doesn't have. Shapes come from the annotation store,
    in data coordinates: x and y run 0-512 with y pointing up.
    """
    size = IMG_SIZE * scale
    base = _xray_source_image(xray_figure).resize((size, size), PILImage.LANCZOS).convert("RGBA")
    overlay = PILImage.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    def px(x, y):
        return (float(x) * scale, (IMG_SIZE - float(y)) * scale)

    labels = []
    for n, ann in enumerate(annotations or [], 1):
        line = ann.get("line") if isinstance(ann.get("line"), dict) else {}
        rgb = _rgb(line.get("color", "#1e3a8a"))
        width = max(1, int(round(float(line.get("width", 2)) * scale)))
        kind = ann.get("type", "rect")
        try:
            if kind == "path":
                nums = [float(v) for v in _NUM.findall(ann.get("path", ""))]
                pts = [px(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
                if len(pts) < 2:
                    continue
                draw.line(pts, fill=rgb + (255,), width=width, joint="curve")
                anchor = min(pts, key=lambda p: (p[1], p[0]))
            else:
                (ax, ay), (bx, by) = px(ann["x0"], ann["y0"]), px(ann["x1"], ann["y1"])
                if kind == "line":
                    draw.line([(ax, ay), (bx, by)], fill=rgb + (255,), width=width)
                    anchor = min((ax, ay), (bx, by), key=lambda p: (p[1], p[0]))
                else:
                    box = [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]
                    shape = draw.ellipse if kind == "circle" else draw.rectangle
                    shape(box, fill=rgb + (28,), outline=rgb + (255,), width=width)
                    anchor = (box[0], box[1])
        except (KeyError, TypeError, ValueError):
            continue
        labels.append((n, anchor, rgb))

    # Number each shape so it matches the "#" column of the findings table
    try:
        font = ImageFont.load_default(size=14 * scale)
    except TypeError:  # Pillow < 10.1
        font = ImageFont.load_default()
    for n, (x, y), rgb in labels:
        text = str(n)
        l, t, r, b = draw.textbbox((0, 0), text, font=font)
        pad = 3 * scale
        x = min(max(x, 0), size - (r - l) - 2 * pad)
        y = min(max(y - (b - t) - 2 * pad, 0), size - (b - t) - 2 * pad)
        draw.rectangle([x, y, x + (r - l) + 2 * pad, y + (b - t) + 2 * pad], fill=rgb + (235,))
        draw.text((x + pad - l, y + pad - t), text, font=font, fill=(255, 255, 255, 255))

    out = io.BytesIO()
    PILImage.alpha_composite(base, overlay).convert("RGB").save(out, format="PNG")
    return out.getvalue()


def _fit(text: str, width: float, font: str, size: float) -> str:
    """Truncate text with an ellipsis so it fits in a table column."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text + "…"


def create_radiology_report(
    xray_figure,
    findings: list,
    patient_info: dict,
    study_info: dict,
    annotations: list = None,
) -> bytes:
    """
    Build a PDF radiology report with:
      - Title page (patient + study info)
      - Full-page annotated X-ray image
      - Findings table
    """
    port_w, port_h = portrait(A4)
    land_w, land_h = landscape(A4)

    out = io.BytesIO()
    writer = PdfWriter()

    # ── Title page ─────────────────────────────────────────────────────────────
    tp = io.BytesIO()
    cp = rl_canvas.Canvas(tp, pagesize=portrait(A4))

    # Header band
    cp.setFillColor(colors.HexColor("#0d9488"))
    cp.rect(0, port_h - 2.2 * inch, port_w, 2.2 * inch, fill=1, stroke=0)

    cp.setFillColor(colors.white)
    cp.setFont("Helvetica-Bold", 26)
    cp.drawCentredString(port_w / 2, port_h - 1.0 * inch, "VitalSight Radiology Report")
    cp.setFont("Helvetica", 13)
    cp.drawCentredString(port_w / 2, port_h - 1.65 * inch,
                         f"Generated: {datetime.now().strftime('%B %d, %Y  %H:%M')}")

    # Patient / study info table
    info_y = port_h - 3.2 * inch
    items = [
        ("Patient Name",    patient_info.get("name", "—")),
        ("Patient ID",      patient_info.get("patient_id", "—")),
        ("Age / Gender",    f"{patient_info.get('age','—')} / {patient_info.get('gender','—')}"),
        ("Study ID",        study_info.get("study_id", "—")),
        ("Accession",       study_info.get("accession", "—")),
        ("Study Date",      study_info.get("study_date", "—")),
        ("View",            study_info.get("view_position", "—")),
        ("Referring Physician", study_info.get("referrer", "—")),
    ]
    cp.setFont("Helvetica-Bold", 10)
    cp.setFillColor(colors.HexColor("#1e293b"))
    for label, value in items:
        cp.setFont("Helvetica-Bold", 10)
        cp.setFillColor(colors.HexColor("#475569"))
        cp.drawString(1.0 * inch, info_y, f"{label}:")
        cp.setFont("Helvetica", 10)
        cp.setFillColor(colors.HexColor("#1e293b"))
        cp.drawString(3.0 * inch, info_y, str(value))
        info_y -= 0.32 * inch

    # Disclaimer
    cp.setFont("Helvetica-Oblique", 8)
    cp.setFillColor(colors.HexColor("#94a3b8"))
    cp.drawCentredString(port_w / 2, 0.6 * inch,
                         "SYNTHETIC DATA — FOR DEMONSTRATION PURPOSES ONLY")
    cp.save()
    tp.seek(0)
    writer.add_page(PdfReader(tp).pages[0])

    # ── Annotated X-ray page ───────────────────────────────────────────────────
    xr = io.BytesIO()
    cl = rl_canvas.Canvas(xr, pagesize=landscape(A4))

    cl.setFillColor(colors.HexColor("#0d9488"))
    cl.setFont("Helvetica-Bold", 16)
    cl.drawString(0.8 * inch, land_h - 0.7 * inch, "Imaging Study")

    xray_bytes = render_xray_png(xray_figure, annotations)
    reader = ImageReader(io.BytesIO(xray_bytes))
    img_w = img_h = 6.6 * inch  # the X-ray is square
    x_off = (land_w - img_w) / 2
    y_off = (land_h - img_h) / 2 - 0.15 * inch
    cl.drawImage(reader, x_off, y_off, width=img_w, height=img_h)

    cl.setFont("Helvetica", 7)
    cl.setFillColor(colors.HexColor("#94a3b8"))
    cl.drawCentredString(land_w / 2, 0.35 * inch,
                         "SYNTHETIC — NOT FOR CLINICAL USE")
    cl.save()
    xr.seek(0)
    writer.add_page(PdfReader(xr).pages[0])

    # ── Findings table page ────────────────────────────────────────────────────
    if findings:
        ft = io.BytesIO()
        fp = rl_canvas.Canvas(ft, pagesize=portrait(A4))

        fp.setFillColor(colors.HexColor("#0d9488"))
        fp.rect(0, port_h - 1.2 * inch, port_w, 1.2 * inch, fill=1, stroke=0)
        fp.setFillColor(colors.white)
        fp.setFont("Helvetica-Bold", 18)
        fp.drawCentredString(port_w / 2, port_h - 0.75 * inch, "Findings")

        headers = ["#", "Finding", "Location (px)", "Type", "Severity", "Note"]
        col_w   = [0.3, 1.5, 1.8, 0.7, 0.8, 1.4]
        col_x   = [1.0 * inch]
        for w in col_w[:-1]:
            col_x.append(col_x[-1] + w * inch)

        row_y = port_h - 1.7 * inch
        fp.setFont("Helvetica-Bold", 9)
        fp.setFillColor(colors.HexColor("#1e293b"))
        for i, h in enumerate(headers):
            fp.drawString(col_x[i], row_y, h)
        row_y -= 0.05 * inch
        fp.setStrokeColor(colors.HexColor("#e2e8f0"))
        fp.line(0.8 * inch, row_y, port_w - 0.8 * inch, row_y)
        row_y -= 0.28 * inch

        fp.setFont("Helvetica", 9)
        for idx, finding in enumerate(findings, 1):
            if row_y < 1.5 * inch:
                break
            fp.setFillColor(colors.HexColor("#f8fafc") if idx % 2 else colors.white)
            fp.rect(0.8*inch, row_y-0.05*inch, port_w-1.6*inch, 0.28*inch, fill=1, stroke=0)
            fp.setFillColor(colors.HexColor("#1e293b"))
            cells = [
                str(idx),
                finding.get("label", "Unspecified"),
                finding.get("location", "—"),
                finding.get("shape_type", "rect"),
                finding.get("severity", "—"),
                finding.get("note", ""),
            ]
            for i, cell in enumerate(cells):
                fp.drawString(col_x[i], row_y, _fit(str(cell), col_w[i] * inch - 6, "Helvetica", 9))
            row_y -= 0.28 * inch

        fp.setFont("Helvetica-Oblique", 7)
        fp.setFillColor(colors.HexColor("#94a3b8"))
        fp.drawCentredString(port_w / 2, 0.5 * inch, "SYNTHETIC — NOT FOR CLINICAL USE")
        fp.save()
        ft.seek(0)
        writer.add_page(PdfReader(ft).pages[0])

    writer.write(out)
    out.seek(0)
    return out.getvalue()
