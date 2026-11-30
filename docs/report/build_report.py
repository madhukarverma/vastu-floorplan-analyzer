"""Build the two-page project report (docs/report/Vastu_Checker_Project_Report.pdf).

The sample-house results are computed live from examples/*.json, so the table always matches
the code. Needs ReportLab:  pip install reportlab   then:  python docs/report/build_report.py
"""

from __future__ import annotations

import glob
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from vastu_analyzer import __version__, analyse, load_house

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "report" / "Vastu_Checker_Project_Report.pdf"
DATE = "30 November 2026"
REPO = "github.com/madhukarverma/vastu-floorplan-analyzer"
AUTHOR = "Madhukar Verma"
ROLL_NO = "205126061"
INSTITUTE = "National Institute of Technology, Tiruchirappalli (NIT Trichy)"

ACCENT = colors.HexColor("#5b3fd1")
INK = colors.HexColor("#1f1f29")
MUTED = colors.HexColor("#5f6070")
LINE = colors.HexColor("#dcd9ec")
HEAD_BG = colors.HexColor("#efecfb")
GRADE = {"Excellent": "#1e8e3e", "Good": "#2a78d6", "Needs work": "#c98500", "Poor": "#d93025"}

PAGE_W, PAGE_H = A4
MARGIN = 17 * mm
BAND = 33 * mm  # height of the purple title band on page 1


def register_fonts() -> tuple[str, str, str]:
    """Segoe UI on Windows; Helvetica elsewhere."""
    fonts = Path("C:/Windows/Fonts")
    if (fonts / "segoeui.ttf").exists():
        pdfmetrics.registerFont(TTFont("Segoe", str(fonts / "segoeui.ttf")))
        pdfmetrics.registerFont(TTFont("Segoe-Bold", str(fonts / "segoeuib.ttf")))
        pdfmetrics.registerFont(TTFont("Segoe-Semi", str(fonts / "seguisb.ttf")))
        pdfmetrics.registerFont(TTFont("Segoe-Italic", str(fonts / "segoeuii.ttf")))
        pdfmetrics.registerFont(TTFont("Segoe-BoldItalic", str(fonts / "segoeuiz.ttf")))
        # one family, so <b> and <i> inside paragraphs switch to the right font
        pdfmetrics.registerFontFamily(
            "Segoe", normal="Segoe", bold="Segoe-Bold", italic="Segoe-Italic", boldItalic="Segoe-BoldItalic"
        )
        return "Segoe", "Segoe-Bold", "Segoe-Semi"
    return "Helvetica", "Helvetica-Bold", "Helvetica-Bold"


REGULAR, BOLD, SEMI = register_fonts()


def style(name: str, **kw) -> ParagraphStyle:  # type: ignore[no-untyped-def]
    base = {"fontName": REGULAR, "fontSize": 9.2, "leading": 12.6, "textColor": INK}
    base.update(kw)
    return ParagraphStyle(name, **base)


BODY = style("body")
SMALL = style("small", fontSize=8.2, leading=10.6, textColor=MUTED)
H2 = style("h2", fontName=BOLD, fontSize=11.5, leading=14, textColor=ACCENT, spaceBefore=7, spaceAfter=3)
BULLET = style("bullet", leftIndent=11, bulletIndent=2, spaceAfter=1.5)
CELL = style("cell", fontSize=8.3, leading=10.4)
CELL_B = style("cellb", fontName=SEMI, fontSize=8.3, leading=10.4)
KPI_NUM = style("kpi", fontName=BOLD, fontSize=20, leading=23)
KPI_TXT = style("kpit", fontSize=8, leading=10, textColor=MUTED)
FORMULA = style("formula", fontName=SEMI, fontSize=9.2, leading=13, leftIndent=11, textColor=INK)


def heading(n: int, text: str) -> Paragraph:
    return Paragraph(f"{n}&nbsp;&nbsp;{text}", H2)


def bullets(items: list[str]) -> list[Paragraph]:
    return [Paragraph(item, BULLET, bulletText="\u2022") for item in items]


def table(rows: list[list], widths: list[float], header: bool = True) -> Table:
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    cmds = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
    ]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("LINEBELOW", (0, 0), (-1, 0), 0.8, ACCENT)]
    t.setStyle(TableStyle(cmds))
    return t


def kpi_strip(items: list[tuple[str, str]], width: float) -> Table:
    cells = [[Paragraph(num, KPI_NUM), Paragraph(text, KPI_TXT)] for num, text in items]
    t = Table([cells], colWidths=[width / len(items)] * len(items))
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEABOVE", (0, 0), (-1, 0), 2, ACCENT),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8f7fd")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEAFTER", (0, 0), (-2, 0), 3, colors.white),
            ]
        )
    )
    return t


def sample_rows() -> list[list]:
    names = {
        "1": "Worst-case house",
        "2": "Builder 3BHK (as built)",
        "3": "East-facing 2BHK flat",
        "4": "Narrow row house",
        "5": "Compact 1BHK studio",
        "6": "Courtyard villa",
        "7": "Well-planned 3BHK",
    }
    rows: list[list] = [
        [
            Paragraph(h, CELL_B)
            for h in ("#", "Sample house", "Size", "North", "Score", "Grade", "After swaps")
        ]
    ]
    for path in sorted(glob.glob(str(ROOT / "examples" / "*.json"))):
        num = Path(path).stem.split("_")[0]
        house = load_house(path)
        result = analyse(house)
        dot = f'<font color="{GRADE[result.grade]}">\u25cf</font>&nbsp;{result.grade}'
        after = f"{result.swaps[-1][2]:.1f}" if result.swaps else "\u2013"
        rows.append(
            [
                Paragraph(num, CELL),
                Paragraph(names.get(num, house.name), CELL),
                Paragraph(f"{house.width:g} \u00d7 {house.depth:g} m", CELL),
                Paragraph(house.north, CELL),
                Paragraph(f"<b>{result.score:.1f}</b>", CELL),
                Paragraph(dot, CELL),
                Paragraph(after, CELL),
            ]
        )
    return rows


def first_page(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.saveState()
    canvas.setFillColor(ACCENT)
    canvas.rect(0, PAGE_H - BAND, PAGE_W, BAND, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont(SEMI, 8.5)
    canvas.drawString(MARGIN, PAGE_H - 10.5 * mm, "PROJECT REPORT")
    canvas.setFont(BOLD, 24)
    canvas.drawString(MARGIN, PAGE_H - 20 * mm, "Vastu Checker")
    canvas.setFont(REGULAR, 10.5)
    canvas.drawString(
        MARGIN,
        PAGE_H - 27 * mm,
        "A rule-based Python app that scores a house floor plan for Vastu Shastra compliance",
    )
    canvas.setFont(REGULAR, 8.5)
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 10.5 * mm, f"Version {__version__[:3]}  \u00b7  {DATE}")
    footer(canvas, doc)
    canvas.restoreState()


def later_page(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.saveState()
    canvas.setFont(SEMI, 8.5)
    canvas.setFillColor(ACCENT)
    canvas.drawString(MARGIN, PAGE_H - 11 * mm, "Vastu Checker \u00b7 Project report")
    canvas.setFillColor(MUTED)
    canvas.setFont(REGULAR, 8.5)
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 11 * mm, f"Version {__version__[:3]}  \u00b7  {DATE}")
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, PAGE_H - 13 * mm, PAGE_W - MARGIN, PAGE_H - 13 * mm)
    footer(canvas, doc)
    canvas.restoreState()


def footer(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.setFont(REGULAR, 7.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 10 * mm, f"{AUTHOR} · Roll No. {ROLL_NO} · NIT Trichy")
    canvas.drawRightString(PAGE_W - MARGIN, 10 * mm, f"Page {doc.page} of 2")


def build() -> None:
    width = PAGE_W - 2 * MARGIN
    doc = BaseDocTemplate(
        str(OUT),
        pagesize=A4,
        title="Vastu Checker: Project Report",
        author=AUTHOR,
        subject="Rule-based Vastu Shastra assessment of house floor plans",
    )
    first = Frame(MARGIN, 16 * mm, width, PAGE_H - BAND - 21 * mm, id="first", leftPadding=0, rightPadding=0)
    later = Frame(MARGIN, 16 * mm, width, PAGE_H - 34 * mm, id="later", leftPadding=0, rightPadding=0)
    doc.addPageTemplates(
        [
            PageTemplate("first", [first], onPage=first_page),
            PageTemplate("later", [later], onPage=later_page),
        ]
    )

    story: list = [NextPageTemplate("later")]
    story.append(
        Paragraph(
            f"Prepared by <b>{AUTHOR}</b> (Roll No. {ROLL_NO}) \u00b7 {INSTITUTE}",
            style("author", fontSize=9.6, leading=12.4, textColor=INK),
        )
    )
    story.append(
        Paragraph(
            f"Master\u2019s programme \u00b7 Python programming project \u00b7 Repository: {REPO} (private)",
            SMALL,
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        kpi_strip(
            [
                ("7", "sample houses, scoring from 17.6 to 91.4"),
                ("23", "automated tests, 97% code coverage"),
                ("0", "runtime dependencies: pure Python"),
                ("4:48", "narrated demo video of every feature"),
            ],
            width,
        )
    )

    story.append(heading(1, "Summary"))
    story.append(
        Paragraph(
            "Vastu Checker is a Python application that reads the floor plan of a house, scores how well it "
            "follows the directional rules of <i>Vastu Shastra</i>, and suggests concrete improvements. The user "
            "draws rooms in a window (or loads a sample), sets the direction of north and clicks <b>Analyse</b>. "
            "The program lays a 3 \u00d7 3 Vastu-Purusha grid over the plan, gives every room points for its "
            "position, combines them into a <b>score out of 100</b>, tries exchanging room uses to raise the score, "
            "and writes a prioritised to-do list that gives both the Vastu reason and the physical reason (sun and "
            "heat) for each suggestion. It meets the project\u2019s key constraint: <b>no artificial intelligence or "
            "machine learning</b> is used; every result follows from geometry and a readable rule book.",
            BODY,
        )
    )

    story.append(heading(2, "Objective and constraints"))
    story += bullets(
        [
            "Take the architectural map of a house as input: room layout, main door and direction of north.",
            "Analyse it with Vastu Shastra logic <i>and</i> physical science, and suggest improvements.",
            "Use no AI or machine learning (no image recognition, no OCR); every result must be explainable.",
            "Keep the design simple enough to present and explain in a classroom.",
        ]
    )

    story.append(heading(3, "Approach"))
    story.append(
        Paragraph(
            "Eight candidate approaches were scored on a weighted decision matrix (fit to the objective, accuracy, "
            "freedom from AI, effort, availability of input, testability). Describing rooms as geometry and "
            "evaluating them with a rule engine ranked first (4.75 of 5), ahead of reading CAD drawings (4.30) and "
            "a drawing-only interface (4.00). Classical image processing (3.10) was rejected as fragile, and "
            "machine-learning segmentation was excluded by the constraint. Version 1.0 implemented the full "
            "research model (polygon geometry, solar-position physics and an optimiser), documented in an "
            "8-page paper. Version 2 simplifies it for teaching: rooms are rectangles drawn in a Tkinter window, "
            "and the sun check uses fixed values derived from that physics model.",
            BODY,
        )
    )

    story.append(heading(4, "How it works"))
    steps = [
        ("1\u20132", "Describe and check: rooms are rectangles; no overlaps, nothing outside the house."),
        ("3", "Find north: the compass labels turn with the drawing."),
        ("4", "Lay the 3 \u00d7 3 Vastu-Purusha grid; the centre box is the Brahmasthan."),
        ("5", "Measure each room\u2019s share of every box (rectangle overlap)."),
        ("6a", "Vastu rules: best / good / okay / bad boxes earn 10 / 7 / 5 / 0 points."),
        ("6b", "Sun check: west walls reach about 65&nbsp;\u00b0C in a Delhi summer, so suggest shade."),
        ("7", "Score: an importance-weighted average, 0\u2013100, with a grade."),
        ("8", "Swap game: exchange room uses when that raises the score."),
        ("9", "Report: to-do list with Vastu and science reasons, plus a coloured map."),
    ]
    step_rows = [[Paragraph("Step", CELL_B), Paragraph("What happens", CELL_B)]]
    step_rows += [[Paragraph(f"<b>{a}</b>", CELL), Paragraph(b, CELL)] for a, b in steps]
    left = table(step_rows, [11 * mm, 88 * mm])
    shot = ROOT / "docs" / "figures" / "app_screenshot.png"
    img_w = width - 103 * mm
    shot_w, shot_h = ImageReader(str(shot)).getSize()
    pic = Image(str(shot), width=img_w, height=img_w * shot_h / shot_w)
    caption = Paragraph(
        "The app after <b>Analyse</b>: rooms coloured green / yellow / red by points, the score banner "
        "and the colour-coded report card.",
        style("cap", fontSize=7.6, leading=9.6, textColor=MUTED),
    )
    side = Table([[pic], [caption]], colWidths=[img_w])
    side.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    two = Table([[left, side]], colWidths=[103 * mm, img_w])
    two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(two)

    scoring = [
        heading(5, "Scoring model"),
        Paragraph(
            "Room points (0\u201310)  =  \u03a3 (share of the room in a box \u00d7 points for that box)",
            FORMULA,
        ),
        Paragraph(
            "House score (0\u2013100)  =  100 \u00d7 \u03a3 (importance \u00d7 points) \u00f7 \u03a3 (importance \u00d7 10)",
            FORMULA,
        ),
        Spacer(1, 3),
        Paragraph(
            "Importance: kitchen, master bedroom, pooja room, toilet and main door count \u00d73; bedrooms, living "
            "room, staircase and the open centre \u00d72; other rooms \u00d71. Grades: Excellent \u2265 80, "
            "Good 60\u201380, Needs work 40\u201360, Poor below 40.",
            BODY,
        ),
    ]
    story.append(KeepTogether(scoring))  # keep the whole section on one page

    story.append(heading(6, "Results"))
    story.append(
        table(sample_rows(), [8 * mm, 46 * mm, 26 * mm, 16 * mm, 16 * mm, 30 * mm, width - 142 * mm])
    )
    story.append(Spacer(1, 4))
    story += bullets(
        [
            "Scores spread across every grade, from 17.6 for the worst-case house to 91.4 for the well-planned 3BHK.",
            "The swap game finds large gains without moving a wall: the builder 3BHK rises from 48.2 to 67.2 "
            "with three exchanges of room use.",
            "Orientation dominates: turning the Compact 1BHK studio so that north points right drops its score "
            "from 82.4 to 44.5.",
            "Physics supports part of the tradition: east and west walls get the same daily sunshine, but the west "
            "wall peaks about 6.5&nbsp;\u00b0C hotter (65.1 vs 58.6&nbsp;\u00b0C), consistent with \u201cheavy south-west, "
            "open north-east\u201d.",
        ]
    )

    story.append(heading(7, "Engineering and quality"))
    story += bullets(
        [
            "Pure Python 3.10\u20133.13 with no runtime dependencies: about 880 lines of analysis code and 730 "
            "for the window app.",
            "Window app: drawing, drag-to-move and swap, collision detection, add-by-size, 50-step undo, keyboard "
            "shortcuts, full screen and a colour-coded report; plus a command-line interface.",
            "23 automated tests (97% coverage), strict type checking (mypy) and linting (ruff).",
            "GitHub Actions runs 10 jobs on every push: lint and type check, tests on Ubuntu and Windows with "
            "Python 3.10\u20133.13, and a package build.",
            "Open-source repository: MIT licence, changelog, contribution guide, security policy and citation file.",
        ]
    )

    story.append(heading(8, "Deliverables"))
    deliverables = [
        ("Application and tests", "src/vastu_analyzer/, tests/"),
        ("Seven sample houses with their reports", "examples/"),
        (
            "Ranked solution approaches; step-by-step procedure and flowchart",
            "docs/approaches.md, docs/procedure.md",
        ),
        ("Presentation guide (slides, live demo script, likely questions)", "docs/presentation-guide.md"),
        ("Research paper on the full v1.0 model (8 pages)", "docs/paper/"),
        ("Narrated demo video (4:48, 1080p) and its script", "video/"),
        ("This project report and its generator", "docs/report/"),
    ]
    rows = [[Paragraph("Item", CELL_B), Paragraph("Location in the repository", CELL_B)]]
    rows += [
        [Paragraph(a, CELL), Paragraph(f'<font name="Courier" size="8">{b}</font>', CELL)]
        for a, b in deliverables
    ]
    story.append(table(rows, [104 * mm, width - 104 * mm]))

    story.append(heading(9, "Limitations and next steps"))
    story += bullets(
        [
            "Rooms and the house outline are rectangles, there is one main door, and north is limited to four "
            "directions.",
            "Sun values are fixed for New Delhi. Vastu sources differ on a few placements, so the rule book is a "
            "documented consensus that is easy to edit in one file.",
            "Next steps: L-shaped rooms, importing CAD (DXF) drawings, city-specific sun data and multi-storey "
            "houses.",
        ]
    )
    doc.build(story)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
