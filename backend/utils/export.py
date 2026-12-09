import csv
import io
import re
from datetime import datetime
from typing import Iterable, List, Optional
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MEDIA_TYPES = {
    "csv": "text/csv",
    "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
EXTENSIONS = {"csv": "csv", "excel": "xlsx", "pdf": "pdf"}


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (list, tuple)):
        return ", ".join(_cell(v) for v in value)
    return str(value)


def to_csv(columns: List[str], rows: Iterable[dict], headers: Optional[List[str]] = None) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers or columns)
    for r in rows:
        writer.writerow([_cell(r.get(c)) for c in columns])
    return buf.getvalue().encode("utf-8-sig")


def to_excel(columns: List[str], rows: Iterable[dict], headers: Optional[List[str]] = None,
             sheet_title: str = "Report") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"\s*[\\/*?:\[\]]+\s*", " ", sheet_title)[:31].strip() or "Report"  # Excel rejects these
    ws.append(headers or columns)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for r in rows:
        ws.append([_cell(r.get(c)) for c in columns])
    for i, col in enumerate(headers or columns, start=1):
        width = max([len(str(col))] + [len(str(c.value or "")) for c in ws[get_column_letter(i)]][:200])
        ws.column_dimensions[get_column_letter(i)].width = min(width + 2, 60)
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(columns: List[str], rows: Iterable[dict], headers: Optional[List[str]] = None,
           title: str = "Report", summary: Optional[dict] = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"]),
             Paragraph(f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC", styles["Normal"]),
             Spacer(1, 12)]
    if summary:
        data = [[k, _cell(v)] for k, v in summary.items()]
        t = Table(data, hAlign="LEFT")
        t.setStyle(TableStyle([("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story += [t, Spacer(1, 12)]
    cell_style = styles["BodyText"]
    cell_style.fontSize = 7
    cell_style.leading = 9
    data = [headers or columns] + [[Paragraph(_cell(r.get(c)), cell_style) for c in columns] for r in rows]
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def render(fmt: str, columns: List[str], rows: List[dict], headers: Optional[List[str]] = None,
           title: str = "Report", summary: Optional[dict] = None) -> bytes:
    if fmt == "csv":
        return to_csv(columns, rows, headers)
    if fmt == "excel":
        return to_excel(columns, rows, headers, sheet_title=title)
    if fmt == "pdf":
        return to_pdf(columns, rows, headers, title=title, summary=summary)
    raise ValueError(f"Unsupported format: {fmt}")


# Exports return every matching row, not one page; this cap keeps a runaway filter from exhausting memory
EXPORT_LIMIT = 50000
FORMAT = r"^(csv|excel|pdf)$"


def export_query(fmt: str, query, transform, columns: List[str], headers: List[str], title: str,
                 basename: str) -> StreamingResponse:
    """Render every row of a list query (same filters as the page) as a downloadable file."""
    rows = [transform(r) for r in query.limit(EXPORT_LIMIT).all()]
    return file_response(render(fmt, columns, rows, headers, title=title), fmt, basename)


def file_response(content: bytes, fmt: str, basename: str) -> StreamingResponse:
    filename = f"{basename}_{datetime.utcnow():%Y%m%d_%H%M%S}.{EXTENSIONS[fmt]}"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=MEDIA_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
