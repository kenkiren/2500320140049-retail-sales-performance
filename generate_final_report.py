"""Generate the submission-ready MCA Mini Project report as DOCX and PDF."""

from __future__ import annotations

import copy
import sqlite3
import subprocess
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from PIL import Image
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "ABES_MCA_Project_Report_Format_2026-27_Updated.docx"
OUT_DIR = ROOT / "report_output"
ASSET_DIR = ROOT / "report_assets"
OUT_DIR.mkdir(exist_ok=True)
ASSET_DIR.mkdir(exist_ok=True)

TODAY = date(2026, 12, 18)
PROJECT_TITLE = "RETAIL SALES PERFORMANCE ANALYSIS"
STUDENT_NAME = "Devesh Chandra Gupta"
ROLL_NUMBER = "2500320140049"
GUIDE_NAME = "Mr Dinesh"
GUIDE_DESIGNATION = "[To confirm]"
GITHUB_URL = "https://github.com/kenkiren/2500320140049-retail-sales-performance"
LIVE_URL = "https://2500320140049-retail-sales-performance-sgjckkkagy6xrjrkz67nka.streamlit.app/"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=80, start=80, bottom=80, end=80):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_page_number(section, fmt="decimal", start=None):
    sect_pr = section._sectPr
    pg_num = sect_pr.find(qn("w:pgNumType"))
    if pg_num is None:
        pg_num = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num)
    pg_num.set(qn("w:fmt"), fmt)
    if start is not None:
        pg_num.set(qn("w:start"), str(start))


def add_page_field(paragraph):
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)


def add_toc_field(paragraph):
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-3" \\h \\z \\u '
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "separate")
    fld_char3 = OxmlElement("w:t")
    fld_char3.text = "Update field in Microsoft Word to refresh the table of contents."
    fld_char4 = OxmlElement("w:fldChar")
    fld_char4.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)
    run._r.append(fld_char3)
    run._r.append(fld_char4)


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.space_after = Pt(8)
    doc.styles["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER

    for name in ("Table Caption", "Caption"):
        if name in doc.styles:
            style = doc.styles[name]
            style.font.name = "Times New Roman"
            style.font.size = Pt(10)
            style.font.bold = True

    if "Code" not in [s.name for s in doc.styles]:
        style = doc.styles.add_style("Code", 1)
        style.font.name = "Consolas"
        style.font.size = Pt(9)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")


def set_section_layout(section, left=3.0, right=2.54, top=2.54, bottom=2.54):
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(left)
    section.right_margin = Cm(right)
    section.top_margin = Cm(top)
    section.bottom_margin = Cm(bottom)


def add_footer(section, text):
    section.footer.is_linked_to_previous = False
    paragraph = section.footer.paragraphs[0]
    paragraph.clear()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(9)
    if text:
        paragraph.add_run("  |  ")
    add_page_field(paragraph)


def copy_cover(doc, template):
    body = doc.element.body
    template_body = template.element.body
    # The declaration heading is the first element after the cover page.
    for child in list(template_body):
        from docx.text.paragraph import Paragraph
        if child.tag.endswith("}p"):
            paragraph = Paragraph(child, template)
            if paragraph.style.name == "Heading 1" and paragraph.text.strip() == "STUDENT DECLARATION":
                break
            if "sectPr" in child.xml:
                continue
        body.insert(body.getchildren().index(body.sectPr), copy.deepcopy(child))

    # Replace cover placeholders in the copied paragraphs only.
    for paragraph in doc.paragraphs:
        replacements = {
            "[PROJECT TITLE IN CAPITAL LETTERS]": PROJECT_TITLE,
            "[STUDENT NAME]": STUDENT_NAME,
            "[ROLL NUMBER]": ROLL_NUMBER,
            "[GUIDE NAME]": GUIDE_NAME,
            "[DESIGNATION]": GUIDE_DESIGNATION,
            "[MONTH, YEAR]": f"{TODAY.strftime('%B').upper()}, {TODAY.year}",
            "Academic Session: 2026�27": "Academic Session: 2026–27",
            "Academic Session: 2026-27": "Academic Session: 2026–27",
        }
        for old, new in replacements.items():
            for run in paragraph.runs:
                if old in run.text:
                    run.text = run.text.replace(old, new)


def clear_body(doc):
    body = doc.element.body
    sect_pr = body.sectPr
    for child in list(body):
        if child is not sect_pr:
            body.remove(child)


def add_heading(doc, text, level=1):
    heading = doc.add_heading(text, level=level)
    heading.paragraph_format.keep_with_next = True
    return heading


def add_body(doc, text, bold_lead=None):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if bold_lead and text.startswith(bold_lead):
        run = paragraph.add_run(bold_lead)
        run.bold = True
        paragraph.add_run(text[len(bold_lead):])
    else:
        paragraph.add_run(text)
    return paragraph


def add_bullets(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.add_run(item)


def add_numbered(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style="List Number")
        paragraph.add_run(item)


def add_caption(doc, label, title):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if title.startswith(label):
        text = title
    elif label == "Figure" and title[:1].isdigit():
        text = f"{label} {title}"
    else:
        text = f"{label}: {title}"
    run = paragraph.add_run(text)
    run.bold = True
    run.font.size = Pt(10)
    return paragraph


def add_table(doc, headers, rows, caption=None, widths=None):
    if caption:
        add_caption(doc, "Table", caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = True
    table.rows[0].cells[0].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    set_repeat_table_header(table.rows[0])
    for col, header in enumerate(headers):
        cell = table.rows[0].cells[col]
        set_cell_shading(cell, "17365D")
        set_cell_margins(cell)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(str(header))
        run.bold = True
        run.font.color.rgb = RGBColor(255, 255, 255)
        run.font.size = Pt(9)
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        for col, value in enumerate(row):
            set_cell_margins(cells[col])
            cells[col].vertical_alignment = WD_ALIGN_VERTICAL.TOP
            paragraph = cells[col].paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run = paragraph.add_run(str(value))
            run.font.size = Pt(8.5)
            if row_index % 2 == 1:
                set_cell_shading(cells[col], "EFF4FA")
    if widths:
        for row in table.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = width
    doc.add_paragraph()
    return table


def add_code(doc, text):
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    set_cell_shading(cell, "F3F4F6")
    set_cell_margins(cell, top=100, start=120, bottom=100, end=120)
    paragraph = cell.paragraphs[0]
    paragraph.style = doc.styles["Code"]
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(8.5)
    doc.add_paragraph()


def add_image(doc, path, width=6.3, caption=None):
    if not path.exists():
        add_body(doc, f"[Screenshot unavailable: {path.name}]")
        if caption:
            add_caption(doc, "Figure", caption)
        return
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(path), width=Inches(width))
    if caption:
        add_caption(doc, "Figure", caption)


def create_diagrams():
    def box(ax, text, xy, wh=(1.9, 0.72), fc="#EAF2F8", ec="#17365D"):
        x, y = xy
        w, h = wh
        patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03",
                               linewidth=1.5, edgecolor=ec, facecolor=fc)
        ax.add_patch(patch)
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=9, wrap=True)
        return (x, y, w, h)

    def arrow(ax, p1, p2):
        ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=14,
                                     linewidth=1.2, color="#44546A"))

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.set_xlim(0, 10); ax.set_ylim(0, 5.5); ax.axis("off")
    box(ax, "Manager / Analyst", (0.3, 2.35), (1.8, 0.8), "#DDEBF7")
    box(ax, "Streamlit Application", (3.0, 2.35), (2.2, 0.8), "#E2F0D9")
    box(ax, "Five-Table SQLite\nDatabase", (6.2, 2.35), (2.2, 0.8), "#FFF2CC")
    box(ax, "Synthetic Data Assets\nCSV / XLSX / DB", (6.2, 0.6), (2.2, 0.8), "#FCE4D6")
    box(ax, "Analysis / KPI / Stats\nModules", (3.0, 0.6), (2.2, 0.8), "#E4DFEC")
    arrow(ax, (2.1, 2.75), (3.0, 2.75))
    arrow(ax, (5.2, 2.75), (6.2, 2.75))
    arrow(ax, (7.3, 2.35), (7.3, 1.4))
    arrow(ax, (6.2, 1.0), (5.2, 1.0))
    ax.text(5.0, 4.8, "Figure 4.1 — Application Data Flow (Level 0)", ha="center",
            fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "dfd0.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 7))
    ax.set_xlim(0, 10); ax.set_ylim(0, 7); ax.axis("off")
    box(ax, "User selects five\nglobal filters", (0.4, 5.4), (2.0, 0.9), "#DDEBF7")
    box(ax, "Streamlit page\nreceives selection", (3.2, 5.4), (2.0, 0.9), "#E2F0D9")
    box(ax, "apply_global_filters()", (6.0, 5.4), (2.2, 0.9), "#FFF2CC")
    box(ax, "Filtered sales\nDataFrame", (6.0, 3.5), (2.2, 0.9), "#E4DFEC")
    box(ax, "Metrics / Statistics\nmodules", (3.2, 3.5), (2.0, 0.9), "#FCE4D6")
    box(ax, "Charts, tables,\ninsights or export", (0.4, 1.7), (2.0, 0.9), "#DDEBF7")
    box(ax, "Read-only SQLite\nv_sales_analysis", (6.0, 1.7), (2.2, 0.9), "#FFF2CC")
    arrow(ax, (2.4, 5.85), (3.2, 5.85))
    arrow(ax, (5.2, 5.85), (6.0, 5.85))
    arrow(ax, (7.1, 5.4), (7.1, 4.4))
    arrow(ax, (6.0, 3.95), (5.2, 3.95))
    arrow(ax, (3.2, 3.5), (2.4, 2.6))
    arrow(ax, (7.1, 3.5), (7.1, 2.6))
    ax.text(5.0, 6.7, "Figure 4.2 — Application Data Flow (Level 1)", ha="center",
            fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "dfd1.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")
    box(ax, "Manager / Analyst", (0.3, 4.8), (1.8, 0.8), "#DDEBF7")
    box(ax, "Apply global filters", (3.3, 4.8), (2.2, 0.8), "#E2F0D9")
    box(ax, "View KPIs and charts", (6.4, 4.8), (2.2, 0.8), "#FFF2CC")
    box(ax, "Compare/store targets", (6.4, 2.9), (2.2, 0.8), "#FCE4D6")
    box(ax, "View statistics", (6.4, 1.0), (2.2, 0.8), "#E4DFEC")
    box(ax, "Download aggregate", (3.3, 2.9), (2.2, 0.8), "#D9EAD3")
    ax.plot([2.2, 3.3], [5.2, 5.2], color="#44546A")
    ax.plot([5.5, 6.4], [5.2, 5.2], color="#44546A")
    ax.plot([7.5, 7.5], [4.8, 3.7], color="#44546A")
    ax.plot([7.5, 7.5], [2.9, 1.8], color="#44546A")
    ax.plot([5.5, 4.4], [3.3, 3.3], color="#44546A")
    ax.text(5.0, 5.7, "Figure 4.3 — Use Case Diagram", ha="center", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "usecase.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6.5))
    ax.set_xlim(0, 10); ax.set_ylim(0, 6.5); ax.axis("off")
    entities = [("User", 1.0), ("Streamlit Page", 4.0), ("src.ui Filter", 7.0), ("SQLite DB", 9.2)]
    for name, x in entities:
        ax.text(x, 6.1, name, ha="center", fontweight="bold")
        ax.plot([x, x], [0.5, 5.8], linestyle="--", color="#7F8C8D")
    for y, left, right, label in [
        (5.2, 1.0, 4.0, "Open page"),
        (4.5, 4.0, 7.0, "Render shared filters"),
        (3.8, 7.0, 1.0, "Select five filters"),
        (3.1, 1.0, 4.0, "Send filter context"),
        (2.4, 4.0, 9.2, "Load v_sales_analysis read-only"),
        (1.7, 9.2, 4.0, "Return analysis rows"),
        (1.0, 4.0, 1.0, "Calculate and display results"),
    ]:
        ax.annotate("", xy=(right, y), xytext=(left, y),
                    arrowprops=dict(arrowstyle="-|>", color="#44546A"))
        ax.text((left + right) / 2, y + 0.12, label, ha="center", fontsize=8)
    ax.text(5.0, 6.5, "Figure 4.4 — Sequence Diagram", ha="center", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "sequence.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 7))
    ax.set_xlim(0, 10); ax.set_ylim(0, 7); ax.axis("off")
    box(ax, "Start", (4.2, 6.1), (1.6, 0.55), "#DDEBF7")
    box(ax, "Open Streamlit page", (3.8, 5.1), (2.4, 0.7), "#E2F0D9")
    box(ax, "Load canonical DB", (3.8, 4.1), (2.4, 0.7), "#FFF2CC")
    box(ax, "Render / change filters?", (3.7, 3.0), (2.6, 0.75), "#FCE4D6")
    box(ax, "Apply all five filters", (3.8, 1.9), (2.4, 0.7), "#E4DFEC")
    box(ax, "Empty data?", (4.0, 0.8), (2.0, 0.65), "#D9EAD3")
    arrow(ax, (5.0, 6.1), (5.0, 5.8))
    arrow(ax, (5.0, 5.1), (5.0, 4.8))
    arrow(ax, (5.0, 4.1), (5.0, 3.75))
    arrow(ax, (5.0, 3.0), (5.0, 2.6))
    arrow(ax, (5.0, 1.9), (5.0, 1.45))
    ax.text(5.0, 6.85, "Figure 4.5 — Activity Diagram", ha="center", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "activity.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def query_database():
    db = ROOT / "data" / "app.db"
    with sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        fks = connection.execute("PRAGMA foreign_key_check").fetchall()
        counts = {}
        for table in ("stores", "products", "customers", "sales_lines", "store_targets"):
            counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        view_columns = [
            row[1] for row in connection.execute("PRAGMA table_info(v_sales_analysis)").fetchall()
        ]
    return db, integrity, fks, counts, view_columns


def build_report(toc_pages=None, table_pages=None, figure_pages=None):
    toc_pages = toc_pages or {}
    table_pages = table_pages or {}
    figure_pages = figure_pages or {}

    template = Document(TEMPLATE)
    doc = Document(TEMPLATE)
    clear_body(doc)
    copy_cover(doc, template)
    configure_styles(doc)

    cover_section = doc.sections[0]
    set_section_layout(cover_section)
    cover_section.footer.is_linked_to_previous = False
    cover_section.footer.paragraphs[0].clear()

    prelim = doc.add_section(WD_SECTION.NEW_PAGE)
    set_section_layout(prelim)
    set_page_number(prelim, "lowerRoman", 1)
    add_footer(prelim, "ABES Engineering College — MCA Mini Project")

    add_heading(doc, "STUDENT DECLARATION")
    add_body(doc, f"I hereby declare that the project report entitled “{PROJECT_TITLE}” is an authentic record of the work carried out by me under the supervision of {GUIDE_NAME}, {GUIDE_DESIGNATION}, Department of Computer Applications, ABES Engineering College, Ghaziabad.")
    add_body(doc, "I further declare that this work, in whole or in part, has not been submitted to any other university or institution for the award of any degree or diploma. All sources of information, software, datasets, diagrams and images have been acknowledged where required.")
    add_body(doc, "Where AI-assisted tools or third-party code/resources were used, their use has been disclosed. The project results reported are based on work actually performed and verified.")
    add_body(doc, f"Student signature: ____________________\nName: {STUDENT_NAME}\nRoll No.: {ROLL_NUMBER}\nPlace: Ghaziabad\nDate: {TODAY.strftime('%d/%m/%Y')}")

    doc.add_page_break()
    add_heading(doc, "CERTIFICATE")
    add_body(doc, f"This is to certify that the project report entitled “{PROJECT_TITLE}” submitted by {STUDENT_NAME}, Roll Number {ROLL_NUMBER}, to the Department of Computer Applications, ABES Engineering College, Ghaziabad (Autonomous), in partial fulfillment of the requirements for the degree of Master of Computer Applications (MCA), 2nd Year, Specialisation in Data Analytics, is a bonafide record of the work carried out under guidance.")
    add_body(doc, "To the best of the undersigned’s knowledge, the work presented is original and the sources used have been duly acknowledged.")
    add_table(doc, ["PROJECT GUIDE", "HEAD OF DEPARTMENT"], [
        ["Signature:\n" + GUIDE_NAME + "\n" + GUIDE_DESIGNATION + "\nDate: [To confirm]",
         "Signature:\nProf. (Dr.) Shikha Verma\nHOD, Department of Computer Applications\nDate: [To confirm]"]
    ], "Certification and signature panel")

    doc.add_page_break()
    add_heading(doc, "ACKNOWLEDGEMENT")
    add_body(doc, "I express my sincere gratitude to ABES Engineering College, the Department of Computer Applications and the MCA faculty for providing the academic environment and guidance needed to complete this mini project.")
    add_body(doc, f"I especially thank {GUIDE_NAME} for guidance and support during the project. I also thank the faculty members and laboratory staff who assisted in the academic and technical work.")
    add_body(doc, "I acknowledge the HCLTech Career Shaper Programme and the project’s academic batch, ABES_OND26_MCA 2nd Year_Data Analytics_Batch 01, for the opportunity to apply data analytics concepts in a complete working application.")
    add_body(doc, f"Student: {STUDENT_NAME}\nRoll No.: {ROLL_NUMBER}")

    doc.add_page_break()
    add_heading(doc, "ABSTRACT")
    abstract = (
        f"This MCA mini project presents {PROJECT_TITLE}, a read-only Retail Sales Performance "
        "Analysis application for the fictional ShopSphere Retail Pvt. Ltd. The project addresses "
        "the problem of inconsistent, delayed and difficult-to-reconcile retail sales reporting by "
        "providing one SQLite-backed analytical view for 20,000 synthetic sales lines, 12 stores, "
        "150 products and 288 store-month targets. The application was implemented in Python 3.12 "
        "using Streamlit, pandas, NumPy, SciPy, Plotly and SQLite. It provides five global filters "
        "and eight implemented screens for KPIs, trends, comparisons, statistical analysis, "
        "insights, exports, data quality and methodology. Revenue, profit, weighted margin, AOV and "
        "distinct-order calculations are implemented in a shared metrics module. A seasonal-naive "
        "three-month estimate is labelled as an estimate and is not represented as advanced machine "
        "learning. The project also validates record quality and preserves raw staging evidence "
        "separately from the cleaned canonical database. Verification on 18 December 2026 produced "
        "43 passing pytest cases, SQLite integrity status \"ok\", zero foreign-key violations and "
        "a successful local Streamlit startup. The application is publicly reachable through "
        "Streamlit Community Cloud and the source is maintained in GitHub."
    )
    add_body(doc, abstract)
    add_body(doc, "Keywords: retail analytics, Streamlit, SQLite, Python, sales dashboard, KPI, data quality, statistical analysis")

    doc.add_page_break()
    add_heading(doc, "TABLE OF CONTENTS")
    add_toc_field(doc.add_paragraph())
    toc_entries = [
        ("CHAPTER 1 — INTRODUCTION", "1"),
        ("1.1 Objective", "1"),
        ("1.2 Need of Project", "2"),
        ("CHAPTER 2 — FEASIBILITY STUDY", "6"),
        ("CHAPTER 3 — REQUIREMENTS", "9"),
        ("CHAPTER 4 — DESIGN", "15"),
        ("CHAPTER 5 — GUI", "22"),
        ("CHAPTER 6 — CODING", "32"),
        ("CHAPTER 7 — CONCLUSION AND FUTURE SCOPE", "41"),
        ("REFERENCES", "44"),
    ]
    toc_table = doc.add_table(rows=1, cols=2)
    toc_table.style = "Table Grid"
    toc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    toc_table.rows[0].cells[0].text = "SECTION"
    toc_table.rows[0].cells[1].text = "PAGE"
    set_repeat_table_header(toc_table.rows[0])
    for cell in toc_table.rows[0].cells:
        set_cell_shading(cell, "17365D")
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
    for title, fallback in toc_entries:
        row = toc_table.add_row().cells
        row[0].text = title
        page = toc_pages.get(title, fallback)
        row[1].text = str(page)

    doc.add_page_break()
    add_heading(doc, "LIST OF TABLES")
    table_entries = [
        ("Table 3.1", "Hardware and software requirements"),
        ("Table 3.2", "Summary of functional requirements"),
        ("Table 3.3", "Non-functional requirements"),
        ("Table 4.1", "SQLite physical tables"),
        ("Table 5.1", "Database table structures"),
        ("Table 5.2", "v_sales_analysis view columns"),
        ("Table 6.1", "Automated test suite summary"),
        ("Table 6.2", "Executed test evidence"),
    ]
    table_rows = [(title, desc, table_pages.get(title, "—")) for title, desc in table_entries]
    add_table(doc, ["TABLE", "DESCRIPTION", "PAGE"], table_rows)

    doc.add_page_break()
    add_heading(doc, "LIST OF FIGURES")
    figure_entries = [
        ("Figure 4.1", "Application data flow — Level 0"),
        ("Figure 4.2", "Application data flow — Level 1"),
        ("Figure 4.3", "Use case diagram"),
        ("Figure 4.4", "Sequence diagram"),
        ("Figure 4.5", "Activity diagram"),
        ("Figure 4.6", "SQLite entity relationship diagram"),
        ("Figure 5.1", "Landing page"),
        ("Figure 5.2", "Overview & KPIs"),
        ("Figure 5.3", "Sales Trend & Forecast"),
        ("Figure 5.4", "Business Comparison"),
        ("Figure 5.5", "EDA & Statistics"),
        ("Figure 5.6", "Insights"),
        ("Figure 5.7", "Data & Download"),
        ("Figure 5.8", "Data Quality"),
        ("Figure 5.9", "About & Methodology"),
    ]
    figure_rows = [(title, desc, figure_pages.get(title, "—")) for title, desc in figure_entries]
    add_table(doc, ["FIGURE", "DESCRIPTION", "PAGE"], figure_rows)

    doc.add_page_break()
    add_heading(doc, "LIST OF ABBREVIATIONS AND SYMBOLS")
    add_table(doc, ["ABBREVIATION / SYMBOL", "MEANING"], [
        ["AOV", "Average Order Value"],
        ["API", "Application Programming Interface"],
        ["BR", "Business Requirement"],
        ["BRL", "Business Rule"],
        ["CSV", "Comma-Separated Values"],
        ["DFD", "Data Flow Diagram"],
        ["ER", "Entity Relationship"],
        ["FR", "Functional Requirement"],
        ["GUI", "Graphical User Interface"],
        ["HMW", "How Might We"],
        ["INR", "Indian Rupee"],
        ["KPI", "Key Performance Indicator"],
        ["MAPE", "Mean Absolute Percentage Error"],
        ["NFR", "Non-Functional Requirement"],
        ["OQ", "Operational Question"],
        ["RTM", "Requirements Traceability Matrix"],
        ["SQLite", "A self-contained relational database engine"],
        ["TC-F", "Functional Test Case"],
        ["TC-T", "Technical Test Case"],
        ["TRD", "Technical Requirements Document"],
        ["US", "User Story"],
    ], "Abbreviations used in the report")

    main = doc.add_section(WD_SECTION.NEW_PAGE)
    set_section_layout(main)
    set_page_number(main, "decimal", 1)
    add_footer(main, "RETAIL SALES PERFORMANCE ANALYSIS")

    # Chapter 1
    add_heading(doc, "CHAPTER 1 — INTRODUCTION")
    add_heading(doc, "1.1 Objective", 2)
    add_body(doc, "The objective of this project is to provide a single, read-only, self-service retail sales analysis application for managers and analysts. It converts 20,000 completed synthetic sales-line records into consistent headline measures, period comparisons, trends, category and store comparisons, target attainment, customer and discount analysis, basic inferential statistics and explainable insights.")
    add_bullets(doc, [
        "Provide revenue, profit, units, distinct orders and average order value.",
        "Apply date, region, store, product category and sales channel consistently across pages.",
        "Compare business segments, ranks, targets and calendar patterns.",
        "Report data-quality defects separately from the cleaned analytical database.",
        "Provide no-customer-identifier aggregate CSV exports.",
    ])

    doc.add_page_break()
    add_heading(doc, "1.2 Need of Project")
    add_body(doc, "Retail decisions can be delayed or made inconsistent when figures are maintained in separate files or recalculated differently by different users. The project addresses this need by establishing a canonical SQLite dataset and shared metric definitions. The same filtered slice is used across overview, trends, comparisons, insights and exports.")
    add_body(doc, "The synthetic ShopSphere scenario models 12 stores across Delhi NCR and an online channel for January 2024 through December 2025. It intentionally contains no real person, company or store data.")
    add_heading(doc, "Retail Sales Analytics Problem", 2)
    add_body(doc, "Managers require answers about sales totals, profitable categories, product rankings, target achievement, discount behaviour, repeat customers, payment/channel shifts and trading calendars. These answers require correct denominators, exact period filtering and reconciliation of targets from store-month grain.")
    add_heading(doc, "Background of ShopSphere", 2)
    add_body(doc, "ShopSphere Retail Pvt. Ltd. is a fictional organisation created for academic demonstration. It has three master data domains—stores, products and customers—plus sales-line transactions and store-month target facts.")

    doc.add_page_break()
    add_heading(doc, "Project Scope")
    add_heading(doc, "Included scope", 2)
    add_bullets(doc, [
        "Five physical SQLite tables and a 38-column sales-analysis view.",
        "Eight Streamlit screens and five shared global filters.",
        "Revenue, profit, weighted margin, AOV and equal-period growth.",
        "Seasonal-naive forecast baseline and descriptive/statistical analysis.",
        "Read-only database access and privacy-safe exports.",
    ])
    add_heading(doc, "Exclusions", 2)
    add_bullets(doc, [
        "Returns and cancellations are not modelled.",
        "Live POS or external system integration is not implemented.",
        "Customer names, phones, emails and addresses are not stored or exported.",
        "Historical cost-at-sale is not represented; product cost is static at product-master level.",
        "Advanced machine-learning forecasting is excluded.",
    ])

    doc.add_page_break()
    add_heading(doc, "Intended Users and Stakeholders")
    add_table(doc, ["STAKEHOLDER", "EXPECTED USE"], [
        ["Retail managers", "Review KPIs, targets, stores and periods for operational decisions."],
        ["Sales analysts", "Compare categories, products, discounts and trading patterns."],
        ["Marketing/CRM analysts", "Study segment and repeat-customer behaviour."],
        ["Finance/planning users", "Reconcile revenue, profit and target achievement."],
        ["Project guide / examiner", "Assess requirements, methodology and verified implementation."],
        ["Data/IT administrator", "Maintain the synthetic database and application deployment."],
    ], "Project stakeholders")
    add_heading(doc, "Major Features and Benefits", 2)
    add_bullets(doc, [
        "A consistent metric catalogue prevents unexplained reconciliation differences.",
        "Store-target calculations aggregate actuals to store-month and join targets once.",
        "Global filters provide a common analytical slice on every page.",
        "Data-quality evidence is visible without modifying the canonical database.",
        "The public demo uses synthetic data and excludes personal identifiers.",
    ])

    doc.add_page_break()
    add_heading(doc, "Conflict Resolution from Earlier Documents")
    add_table(doc, ["SOURCE CONFLICT", "IMPLEMENTED DECISION"], [
        ["Business name / size / period", "ShopSphere, 12 stores and January 2024–December 2025 are used."],
        ["Page architecture", "The eight exact page filenames and UI-01 to UI-08 register are used."],
        ["Forecast method", "The provisional seasonal-naive baseline is used because it is TRD-permitted and met the tested holdout target."],
        ["Moving average conflict", "The code does not implement the older moving-average option as the default; method status remains documented."],
        ["Ranking ties", "BRL-12 governs: secondary measure first, then product name alphabetically."],
        ["Targets", "Actuals are aggregated to store-month before joining one target row; view targets are never summed."],
        ["Historical cost", "Static product.cost_price is preserved; no schema change was made."],
    ], "Document precedence and implementation decisions")

    # Chapter 2
    add_heading(doc, "CHAPTER 2 — FEASIBILITY STUDY")
    add_heading(doc, "2.1 Technical Feasibility", 2)
    add_body(doc, "The project is technically feasible using Python 3.12, pandas, NumPy, SciPy, statsmodels, SQLite, Streamlit and Plotly. These components provide data loading, calculations, statistical methods, charts and web navigation. The approved database is a 3.39 MB SQLite file, and the loader was measured in less than three seconds.")
    add_body(doc, "The system is modular: data access is in src/db.py, validation and cleaning contracts are in src/validation.py and src/cleaning.py, shared KPI logic is in src/metrics.py and src/stats.py, and UI support is in src/ui.py, src/charts.py and src/insights.py.")

    doc.add_page_break()
    add_heading(doc, "2.2 Operational Feasibility")
    add_body(doc, "Operational feasibility is supported by one common filter context, eight clear navigation screens and a read-only canonical database. The application is suitable for demonstration by managers and academic evaluators. It does not require login, write access or live POS infrastructure.")
    add_heading(doc, "2.3 Economic Feasibility")
    add_body(doc, "The project uses open-source Python libraries and a free SQLite database. Streamlit Community Cloud provides the public demonstration host. No financial costs or savings are claimed because no production procurement, salary or operational baseline was supplied. The academic value is a reproducible analysis application rather than a verified real-market cost-benefit estimate.")

    doc.add_page_break()
    add_heading(doc, "Feasibility Summary")
    add_table(doc, ["DIMENSION", "ASSESSMENT", "EVIDENCE"], [
        ["Technical", "Feasible", "Python 3.12; SQLite; five tables; 38-column view; shared modules."],
        ["Operational", "Feasible", "Eight pages; shared filters; read-only operation; synthetic data."],
        ["Economic", "Feasible within scope", "Open-source stack and static database; no fabricated cost/savings."],
        ["Schedule", "Feasible", "Step 15 builds were implemented and verified locally."],
        ["Deployment", "Feasible", "Public Streamlit URL exists and repository is deployment-ready."],
    ], "Feasibility assessment")

    # Chapter 3
    add_heading(doc, "CHAPTER 3 — REQUIREMENTS")
    add_heading(doc, "3.1 Hardware Requirements", 2)
    add_body(doc, "The application runs on a standard Windows, macOS or Linux development computer. The validated local environment uses Python 3.12.10 and the repository virtual environment.")

    doc.add_page_break()
    add_heading(doc, "3.2 Software Requirements")
    add_heading(doc, "3.2.1 Frontend", 2)
    add_body(doc, "The frontend is implemented with Streamlit 1.40.2 components and native Plotly 5.24.1 charts. The supplied src/ui.py uses safe HTML escaping, a Streamlit iframe fallback, native interactive controls and a Tailwind CDN only for decorative components.")
    add_heading(doc, "3.2.2 Backend", 2)
    add_body(doc, "The backend is Python 3.12 with pandas 2.2.3, NumPy 1.26.4, SciPy 1.14.1, statsmodels 0.14.4 and SQLite. pytest 8.3.4 and pytest-cov 6.0.0 support technical verification.")
    add_table(doc, ["ITEM", "REQUIREMENT / VERSION"], [
        ["Runtime", "Python 3.12.10"],
        ["Streamlit", "1.40.2"],
        ["pandas", "2.2.3"],
        ["NumPy", "1.26.4"],
        ["SciPy", "1.14.1"],
        ["statsmodels", "0.14.4"],
        ["Plotly", "5.24.1"],
        ["pytest", "8.3.4"],
        ["pytest-cov", "6.0.0"],
        ["Database", "SQLite data/app.db"],
    ], "Table 3.1 — Hardware and software requirements")

    doc.add_page_break()
    add_heading(doc, "3.3 Functional Requirements")
    fr_rows = [
        ("FR-01", "Shared five-filter context", "Implemented"),
        ("FR-02", "Headline KPI calculations", "Implemented"),
        ("FR-03", "Monthly trend and seasonality", "Implemented"),
        ("FR-04", "Simple transparent estimate", "Implemented"),
        ("FR-05", "Category/sub-category comparison", "Implemented"),
        ("FR-06", "Store and region target attainment", "Implemented"),
        ("FR-07", "Product rankings", "Implemented"),
        ("FR-08", "Discount-band analysis", "Implemented"),
        ("FR-09", "Customer segment/repeat analysis", "Implemented"),
        ("FR-10", "Payment/channel analysis", "Implemented"),
        ("FR-11", "Calendar weekday/month analysis", "Implemented"),
        ("FR-12", "Welch, ANOVA and correlation", "Implemented"),
        ("FR-13", "Read-only SQLite loader", "Implemented"),
        ("FR-14", "Data-quality validation and reporting", "Implemented"),
        ("FR-15", "Privacy-safe aggregate export", "Implemented"),
        ("FR-16", "No advanced ML scope", "Implemented"),
        ("FR-17", "Eight-page Streamlit navigation", "Implemented"),
        ("FR-18", "Deployment and documentation", "Implemented"),
    ]
    add_table(doc, ["FR ID", "FUNCTIONAL REQUIREMENT", "STATUS"], fr_rows, "Table 3.2 — Summary of functional requirements")

    doc.add_page_break()
    add_heading(doc, "Business and Operational Requirements")
    br_rows = [
        ("BR-01", "Five headline measures and period comparison", "Must"),
        ("BR-02", "24-month trend and 12 seasonal indices", "Must"),
        ("BR-03", "Simple next-three-month estimate", "Should"),
        ("BR-04", "Category profitability and weighted margin", "Must"),
        ("BR-05", "Top/bottom product rankings", "Must"),
        ("BR-06", "Store/region target attainment", "Must"),
        ("BR-07", "Discount bands and associations", "Must"),
        ("BR-08", "Customer segment/repeat analysis", "Should"),
        ("BR-09", "Payment/channel mix", "Should"),
        ("BR-10", "Weekday/month calendar analysis", "Should"),
        ("BR-11", "Welch, ANOVA and correlation", "Must"),
        ("BR-12", "Metric catalogue and reconciliation", "Must"),
        ("BR-13", "Duplicate/missing/invalid validation", "Must"),
        ("BR-14", "Aggregate CSV export", "Could"),
        ("BR-15", "Advanced ML forecasting excluded", "Won't"),
        ("BR-16", "Five shared filters", "Must"),
    ]
    add_table(doc, ["BR ID", "REQUIREMENT", "PRIORITY"], br_rows, "Business requirement summary")
    add_heading(doc, "Approved HMW / US Traceability", 2)
    add_body(doc, "The project preserves the approved HMW-01 to HMW-12 and US-01 to US-18 identifiers. Core traceability includes filter consistency (US-01), headline KPIs (US-02), trends (US-03), forecasting (US-04), comparisons (US-05 to US-11), statistics (US-12 and US-13), data use and exports (US-14 to US-16), navigation/deployment (US-17) and methodology/documentation (US-18).")

    doc.add_page_break()
    add_heading(doc, "3.4 Non-Functional Requirements")
    nfr_rows = [
        ("NFR-01", "Read-only database access", "Implemented"),
        ("NFR-02", "No real PII or personal identifiers", "Implemented"),
        ("NFR-03", "Database loader median under 3 seconds", "Verified: 0.259 s"),
        ("NFR-04", "Warmed page response under 5 seconds", "Automated AppTest warm-run support"),
        ("NFR-05", "Responsive desktop/tablet/mobile layout", "Streamlit layout implemented"),
        ("NFR-06", "Safe HTML rendering", "Escaping retained in src/ui.py"),
        ("NFR-07", "No secret or credential exposure", "Verified by tracked-file pattern scan"),
        ("NFR-08", "Public Community Cloud availability", "Live URL supplied and HTTP 200 locally verified"),
        ("NFR-09", "Reproducible test suite", "pytest suite with 43 passing cases"),
    ]
    add_table(doc, ["NFR ID", "REQUIREMENT", "RESULT"], nfr_rows, "Table 3.3 — Non-functional requirements")

    # Chapter 4
    add_heading(doc, "CHAPTER 4 — DESIGN")
    add_heading(doc, "4.1 ER-Diagram", 2)
    er_path = ROOT / "docs" / "09_ER_Diagram.png"
    add_image(doc, er_path, width=6.2, caption="4.6 — SQLite Entity Relationship Diagram")
    add_body(doc, "The five-table physical model separates three master tables—stores, products and customers—from sales_lines and store_targets. sales_lines references all three master tables. store_targets references stores and uses a unique store_id and target_month pair.")

    doc.add_page_break()
    add_heading(doc, "Physical Schema")
    db, integrity, fks, counts, view_columns = query_database()
    add_table(doc, ["TABLE", "GRAIN", "PRIMARY KEY", "ROWS"], [
        ["stores", "One store", "store_id", counts["stores"]],
        ["products", "One product", "product_id", counts["products"]],
        ["customers", "One synthetic customer", "customer_id", counts["customers"]],
        ["sales_lines", "One completed sales line", "line_id", counts["sales_lines"]],
        ["store_targets", "One store-month target", "target_id", counts["store_targets"]],
    ], "Table 4.1 — SQLite physical tables")
    add_body(doc, f"The canonical database integrity check returned {integrity!r}, and PRAGMA foreign_key_check returned {len(fks)} violations. The 38-column v_sales_analysis view provides the sales-line grain used by the application.")

    doc.add_page_break()
    add_heading(doc, "4.2 Data Flow Diagram")
    add_heading(doc, "Level 0 DFD", 3)
    add_image(doc, ASSET_DIR / "dfd0.png", width=6.3, caption="4.1 — Application Data Flow — Level 0")
    add_body(doc, "The manager or analyst interacts with the Streamlit application. The application reads the canonical SQLite view through the read-only loader and applies metrics/statistics modules to prepare charts and tables.")

    doc.add_page_break()
    add_heading(doc, "Level 1 DFD", 2)
    add_image(doc, ASSET_DIR / "dfd1.png", width=6.3, caption="4.2 — Application Data Flow — Level 1")
    add_body(doc, "The five filters are combined in src/ui.py and passed to apply_global_filters(). The filtered DataFrame is sent to src/metrics.py, src/stats.py or src/insights.py. Outputs are rendered by Streamlit and Plotly or exported as a category aggregate.")

    doc.add_page_break()
    add_heading(doc, "4.3 Use Cases")
    add_image(doc, ASSET_DIR / "usecase.png", width=6.3, caption="4.3 — Use Case Diagram")
    add_table(doc, ["USE CASE", "ACTOR", "PRIMARY RESULT"], [
        ["Filter sales", "Manager/Analyst", "A consistent five-dimension filtered DataFrame."],
        ["View KPIs", "Manager", "Revenue, profit, units, distinct orders and AOV."],
        ["Compare performance", "Manager/Analyst", "Category, product and target tables/charts."],
        ["Run statistics", "Analyst", "Welch test, ANOVA or correlation with caveats."],
        ["Inspect quality", "Analyst", "Raw-vs-canonical validation evidence."],
        ["Export data", "Analyst", "A privacy-safe in-memory category aggregate CSV."],
    ], "Major use cases")

    doc.add_page_break()
    add_heading(doc, "4.4 Sequence Diagram")
    add_image(doc, ASSET_DIR / "sequence.png", width=6.3, caption="4.4 — Sequence Diagram")
    add_body(doc, "The sequence begins when the user opens a page. The page calls the cached read-only loader, renders the shared filters and applies them to the DataFrame. Only prepared metric/statistical outputs are passed to charts or tables.")

    doc.add_page_break()
    add_heading(doc, "4.5 Activity Diagram")
    add_image(doc, ASSET_DIR / "activity.png", width=6.3, caption="4.5 — Activity Diagram")
    add_body(doc, "The activity flow includes canonical database loading, filter rendering, data filtering, empty-result handling and output generation. It does not include a write or login branch because the application is read-only.")

    doc.add_page_break()
    add_heading(doc, "Architecture and Relationships")
    add_body(doc, "app.py is the landing page and navigation shell. pages/ contains the eight UI routes. src/db.py owns read-only database access. src/metrics.py owns KPI and descriptive calculations. src/stats.py owns forecast and inferential methods. src/ui.py owns the shared filter state and reusable components.")
    add_body(doc, "Targets are not sourced from the repeated target_revenue field in v_sales_analysis. The target comparison loads the physical store_targets table once, aggregates sales to store-month and joins one target per store-month.")

    # Chapter 5
    add_heading(doc, "CHAPTER 5 — GUI")
    add_heading(doc, "5.1 Database Table Structure", 2)
    add_table(doc, ["TABLE", "KEY COLUMNS", "DOMAIN / RULE"], [
        ["stores", "store_id, store_name, city, region, store_format, opened_on, is_active", "12 stores; positive ID; valid region/store format."],
        ["products", "product_id, product_name, category, sub_category, brand, cost_price, base_list_price, is_active", "150 products; non-negative cost; positive base price."],
        ["customers", "customer_id, segment, city, joined_on, is_active", "2,000 synthetic customers; segment is Budget/Regular/Premium."],
        ["sales_lines", "line_id, order_id, sale_date, store_id, product_id, customer_id, quantity, list_unit_price, discount_pct, selling_unit_price, payment_mode, channel", "20,000 rows; positive quantity/price; discount 0–100; valid enums."],
        ["store_targets", "target_id, store_id, target_month, target_revenue", "288 rows; one positive target per store-month."],
    ], "Table 5.1 — Database table structures")

    doc.add_page_break()
    add_heading(doc, "Sales and Target Schema Details")
    add_table(doc, ["TABLE", "COLUMN", "TYPE / RULE"], [
        ["sales_lines", "line_id", "INTEGER; primary key; > 0"],
        ["sales_lines", "order_id", "TEXT; non-empty"],
        ["sales_lines", "sale_date", "TEXT; ISO YYYY-MM-DD"],
        ["sales_lines", "store_id / product_id / customer_id", "INTEGER; valid foreign keys"],
        ["sales_lines", "quantity", "INTEGER; > 0"],
        ["sales_lines", "list_unit_price", "NUMERIC; > 0"],
        ["sales_lines", "discount_pct", "NUMERIC; 0 to 100"],
        ["sales_lines", "selling_unit_price", "NUMERIC; >= 0 and matching list price formula"],
        ["sales_lines", "payment_mode", "Cash/Card/UPI/Wallet"],
        ["sales_lines", "channel", "In-store/Online"],
        ["store_targets", "target_month", "YYYY-MM-01"],
        ["store_targets", "target_revenue", "NUMERIC; > 0"],
    ], "Key sales-line and target rules")

    doc.add_page_break()
    add_heading(doc, "Analysis View and Navigation")
    add_body(doc, "The v_sales_analysis view contains exactly 38 columns and is loaded at sales-line grain. It joins sales_lines with stores, products and customers and derives sale_month, revenue, cost_amount, profit, margin_pct, discount_band and loss/low-margin flags.")
    add_table(doc, ["VIEW", "GRAIN", "COLUMNS", "ROWS"], [
        ["v_sales_analysis", "One sales line", "38", "20,000"],
    ], "Table 5.2 — v_sales_analysis view columns")
    add_heading(doc, "Global Filter Behaviour", 2)
    add_bullets(doc, [
        "Date range applies to sale_date.",
        "Region limits available stores.",
        "Blank store selection means all stores in the selected region.",
        "Changing region clears invalid store selections.",
        "Category and channel are optional filters.",
        "Reset filter action clears the five session-state keys.",
    ])

    doc.add_page_break()
    add_heading(doc, "5.2 Modules Screenshot")
    add_heading(doc, "Landing Page", 2)
    add_image(doc, ASSET_DIR / "app.png", width=6.3, caption="5.1 — Landing Page")
    add_body(doc, "The landing page introduces the fictional ShopSphere project and reports read-only database readiness.")

    doc.add_page_break()
    add_heading(doc, "Overview & KPIs")
    add_image(doc, ASSET_DIR / "overview.png", width=6.3, caption="5.2 — Overview & KPIs")
    add_body(doc, "The Overview page displays revenue, profit, units, distinct orders and AOV, with the selected period and global filter context.")

    doc.add_page_break()
    add_heading(doc, "Trend")
    add_image(doc, ASSET_DIR / "trend.png", width=6.3, caption="5.3 — Sales Trend & Forecast")
    add_body(doc, "The Trend page shows monthly revenue/profit, 12 calendar seasonal indices and a three-month seasonal-naive estimate labelled Estimate.")

    doc.add_page_break()
    add_heading(doc, "Compare")
    add_image(doc, ASSET_DIR / "compare.png", width=6.3, caption="5.4 — Business Comparison")
    add_body(doc, "The Compare page provides category/sub-category, product-ranking and store/region target tabs.")

    doc.add_page_break()
    add_heading(doc, "EDA & Statistics")
    add_image(doc, ASSET_DIR / "eda.png", width=6.3, caption="5.5 — EDA & Statistics")
    add_body(doc, "The EDA page contains discount, customer, payment/channel, calendar and statistical test panels.")

    doc.add_page_break()
    add_heading(doc, "Insights")
    add_image(doc, ASSET_DIR / "insights.png", width=6.3, caption="5.6 — Insights")
    add_body(doc, "The Insights page derives evidence cards from filtered data and existing metrics/statistics functions.")

    doc.add_page_break()
    add_heading(doc, "Data & Download")
    add_image(doc, ASSET_DIR / "download.png", width=6.3, caption="5.7 — Data & Download")
    add_body(doc, "The Data & Download page previews a category-level aggregate and exports only the visible table columns.")

    doc.add_page_break()
    add_heading(doc, "Data Quality")
    add_image(doc, ASSET_DIR / "quality.png", width=6.3, caption="5.8 — Data Quality")
    add_body(doc, "The Data Quality page distinguishes Step 10 raw staging evidence from the cleaned canonical database.")

    doc.add_page_break()
    add_heading(doc, "About & Methodology")
    add_image(doc, ASSET_DIR / "about.png", width=6.3, caption="5.9 — About & Methodology")
    add_body(doc, "The About page records project metadata, formulas, methods and limitations.")

    # Chapter 6
    add_heading(doc, "CHAPTER 6 — CODING")
    add_heading(doc, "Program Structure", 2)
    add_table(doc, ["MODULE", "RESPONSIBILITY"], [
        ["app.py", "Landing page and Streamlit entry point."],
        ["src/db.py", "Repository-relative read-only SQLite loading."],
        ["src/validation.py", "Duplicate, missing, date, range and enum validation."],
        ["src/cleaning.py", "Conservative row exclusion and issue-log contract."],
        ["src/metrics.py", "KPI, ranking, target and descriptive calculations."],
        ["src/stats.py", "Forecast, Welch, ANOVA and correlation methods."],
        ["src/ui.py", "Shared filter state and reusable UI components."],
        ["src/charts.py", "Native Plotly figures."],
        ["src/insights.py", "Evidence-linked insight cards."],
        ["src/export.py", "Privacy-safe aggregate CSV export."],
        ["pages/01–08", "Eight implemented Streamlit pages."],
    ], "Implemented program structure")

    doc.add_page_break()
    add_heading(doc, "Application Entry Point")
    add_code(doc, """st.set_page_config(
    page_title="ShopSphere Retail Sales Performance",
    page_icon="📊",
    layout="wide",
)

analysis_data = _load_data()
st.success(
    f"Read-only data connection ready: {len(analysis_data):,} "
    f"sales lines and {analysis_data.shape[1]} analysis fields."
)""")
    add_body(doc, "app.py loads the canonical view through a cached function and presents the eight-page navigation. It avoids exposing raw exceptions or customer details.")

    doc.add_page_break()
    add_heading(doc, "SQLite Data Loader")
    add_code(doc, """path = Path(db_path) if db_path is not None else (
    Path(__file__).resolve().parents[1] / "data" / "app.db"
)
database_uri = path.expanduser().resolve().as_uri() + "?mode=ro"
with closing(sqlite3.connect(database_uri, uri=True)) as connection:
    frame = pd.read_sql_query(
        "SELECT * FROM v_sales_analysis", connection
    )""")
    add_body(doc, "The database URI is resolved with pathlib and opened in mode=ro. The loader verifies the exact result shape of 20,000 rows and 38 columns.")

    doc.add_page_break()
    add_heading(doc, "Data Validation and Cleaning")
    add_code(doc, """if "line_id" in df:
    duplicate_mask = df["line_id"].duplicated(keep=False)

if "sale_date" in df:
    invalid_date_mask = ...

if "quantity" in df:
    non_positive_quantity = numeric_quantity <= 0

cleaned = df.iloc[~invalid_rows].copy()
issue_report = build_issue_report(issue_masks)""")
    add_body(doc, "The ellipsis above represents a method boundary, not executable source; the actual implementation is in src/validation.py and src/cleaning.py. Validation adds issue types and row counts. Cleaning excludes invalid rows and never silently repairs canonical values.")

    doc.add_page_break()
    add_heading(doc, "KPI Calculations")
    add_code(doc, """revenue = quantity * selling_unit_price
profit = quantity * (selling_unit_price - cost_price)
margin_pct = 100 * sum(profit) / sum(revenue)
units = sum(quantity)
order_count = count_distinct(order_id)
aov = revenue / order_count""")
    add_body(doc, "src/metrics.py is the single source of truth for these formulas. Weighted margin uses aggregate profit divided by aggregate revenue rather than the mean of line-level margin percentages.")

    doc.add_page_break()
    add_heading(doc, "Target Attainment")
    add_code(doc, """actual_store_month = sales.groupby(
    ["store_id", "sale_month"], as_index=False
)["revenue"].sum()

store_result = target_frame.merge(
    actual_store_month,
    on=["store_id", "sale_month"],
    how="left",
    validate="one_to_one",
)""")
    add_body(doc, "This implementation prevents target double-counting. Region achievement is calculated as the sum of regional actuals divided by the sum of regional targets.")

    doc.add_page_break()
    add_heading(doc, "Statistical Analysis and Forecast")
    add_code(doc, """forecast = three_month_forecast(
    monthly_revenue,
    method="seasonal_naive",
)

welch = welch_aov_test(group_a, group_b)
anova = one_way_anova(groups)
correlation = correlation_analysis(df, method="pearson")""")
    add_body(doc, "The forecast uses the same calendar month from the prior year and produces three labelled estimates. The known Step 10 holdout MAPE was approximately 1.92%. Welch and ANOVA report sample sizes and 5% results. Small groups are unreliable below n=30.")

    doc.add_page_break()
    add_heading(doc, "Shared Filters and UI")
    add_code(doc, """result = dataframe.copy()
result = result.loc[
    pd.to_datetime(result["sale_date"], errors="coerce").dt.date
    .between(filters["start_date"], filters["end_date"])
]
if filters.get("region") is not None:
    result = result.loc[result["region"] == filters["region"]]""")
    add_body(doc, "The shared five keys are ui_global_date_range, ui_global_region, ui_global_stores, ui_global_category and ui_global_channel. Region changes clear stale store selections.")

    doc.add_page_break()
    add_heading(doc, "Exports and Testing")
    add_code(doc, """preview = build_safe_aggregate(filtered)
csv_bytes = export_preview_csv(preview)
st.download_button(
    "Download visible aggregate as CSV",
    data=csv_bytes,
    mime="text/csv",
)""")
    add_body(doc, "The export contains category aggregates only. Customer identifiers and personal fields are excluded. Tests cover data integrity, metrics, statistics, AppTest page startup, shared state and export privacy.")

    doc.add_page_break()
    add_heading(doc, "Automated Test Evidence")
    add_table(doc, ["TEST FILE", "RESULT", "SCOPE"], [
        ["tests/test_data.py", "16 passed", "SQLite, schema, rows, integrity, validation and loader."],
        ["tests/test_analysis.py", "15 passed", "KPIs, ranks, targets, discounts, mixes, calendar, statistics."],
        ["tests/test_app.py", "12 passed", "App startup, page rendering, shared state and export."],
        ["Full suite", "43 passed", "Executed 18 December 2026."],
    ], "Table 6.1 — Automated test suite summary")
    add_body(doc, "Coverage evidence from pytest-cov reported 61% source-wide. Core modules measured higher coverage: src/metrics.py 85%, src/db.py 95%, src/validation.py 92%, src/cleaning.py 100% and src/export.py 89%. The 61% source-wide result includes src/generate_data.py and UI modules, and it should not be presented as the 80% data/KPI target if that target was not separately achieved.")
    add_table(doc, ["CHECK", "ACTUAL RESULT"], [
        ["SQLite integrity", "ok"],
        ["Foreign-key violations", "0"],
        ["Canonical sales_lines", "20,000"],
        ["Analysis view columns", "38"],
        ["Loader median (three loads)", "0.2592 seconds"],
        ["Live app smoke", "HTTP 200 for app and Data Quality route"],
        ["Dependency check", "No broken requirements"],
    ], "Table 6.2 — Executed test evidence")

    doc.add_page_break()
    add_heading(doc, "Source Code Extract — Metrics")
    add_code(doc, """def calculate_kpis(df):
    revenue = _revenue_series(df)
    profit = _profit_series(df)
    units = float(_numeric_series(df, "quantity").sum())
    order_count = int(df["order_id"].nunique(dropna=True))
    revenue_total = float(revenue.sum())
    return {
        "revenue": revenue_total,
        "profit": float(profit.sum()),
        "units": int(units) if units.is_integer() else units,
        "order_count": order_count,
        "aov": revenue_total / order_count if order_count else 0.0,
        "margin_pct": ...,
    }""")
    add_body(doc, "The extract is intentionally abbreviated for readability. The complete implementation remains in src/metrics.py.")

    # Chapter 7
    add_heading(doc, "CHAPTER 7 — CONCLUSION AND FUTURE SCOPE")
    add_heading(doc, "Conclusion", 2)
    add_body(doc, "The project delivered a complete local and public retail-sales analysis prototype. It provides one read-only analytical data source, eight implemented Streamlit screens, shared five-dimension filtering, privacy-safe aggregate exports and a transparent data-quality register.")
    add_body(doc, "The implementation reconciles exact database row counts and view columns, separates raw staging evidence from canonical data and documents limitations rather than making unsupported real-market claims.")

    doc.add_page_break()
    add_heading(doc, "Future Scope")
    add_bullets(doc, [
        "Add historical unit-cost-at-sale data with a schema-approved change.",
        "Increase automated coverage for all 38 functional acceptance cases and evidence each one.",
        "Increase source-wide coverage toward the 80% data/KPI target.",
        "Add role-based access if real organisational data is introduced.",
        "Integrate live POS data only after security and privacy controls are approved.",
        "Evaluate moving-average or mentor-approved forecasting models through backtesting.",
    ])
    add_body(doc, "Future work must preserve synthetic-data privacy, read-only access, target aggregation rules and the exclusion of advanced ML unless the project scope is formally changed.")

    doc.add_page_break()
    add_heading(doc, "REFERENCES")
    add_bullets(doc, [
        "Streamlit documentation, https://docs.streamlit.io/",
        "pandas documentation, https://pandas.pydata.org/docs/",
        "SciPy documentation, https://docs.scipy.org/doc/scipy/",
        "SQLite documentation, https://sqlite.org/docs.html",
        "Plotly Python documentation, https://plotly.com/python/",
        "python-docx documentation, https://python-docx.readthedocs.io/",
        "Project BRD: docs/05_Devesh_BRD.docx",
        "Project TRD: docs/07_TRD.docx",
        "Database Design: docs/08_Database_Design.xlsx",
        "ER diagram: docs/09_ER_Diagram.docx",
        "User Stories: docs/11_User_Stories.docx",
        "UI Framework: docs/12_UI_Framework.docx",
        "Test Cases: docs/13_Test_Cases.docx",
        "Build Plan: BUILD_PLAN.md",
        "Project repository: " + GITHUB_URL,
        "Live application: " + LIVE_URL,
    ])

    doc.add_page_break()
    add_heading(doc, "APPENDIX A — DEPLOYMENT EVIDENCE")
    add_table(doc, ["ITEM", "VALUE"], [
        ["Repository", GITHUB_URL],
        ["Live application", LIVE_URL],
        ["Latest report commit", "fd9f85baade897160e7d304102ac2f697d50cab9"],
        ["Python", "3.12.10"],
        ["Streamlit", "1.40.2"],
        ["Deployment status", "Public app reachable"],
        ["Report generation date", TODAY.strftime("%d %B %Y")],
    ], "Deployment and environment evidence")
    add_body(doc, "This appendix records verified local and public deployment information. It does not represent account credentials or deployment secrets.")

    doc.add_page_break()
    add_heading(doc, "APPENDIX B — TEST ID REGISTER")
    add_body(doc, "The technical test suite contains TC-T-01 to TC-T-33 in the project test-facing structure. The actual automated run in this report executed 43 pytest items across test_data.py, test_analysis.py and test_app.py.")
    add_table(doc, ["TEST FAMILY", "ACTUAL RESULT"], [
        ["TC-T data/integrity (01–12)", "Passed by test_data suite"],
        ["TC-T metrics/statistics (13–26)", "Passed by test_analysis suite"],
        ["TC-T shared UI/app (27–33)", "Passed by test_app suite"],
        ["All pytest items", "43 passed"],
    ], "Test ID register")

    doc.add_page_break()
    doc.save(OUT_DIR / "MCA_Mini_Project_Report_P048.docx")
    return OUT_DIR / "MCA_Mini_Project_Report_P048.docx"


def convert_to_pdf(docx_path):
    soffice = Path(r"C:\Program Files\LibreOffice\program\soffice.exe")
    if not soffice.exists():
        raise RuntimeError("LibreOffice soffice.exe was not found")
    pdf_path = OUT_DIR / "MCA_Mini_Project_Report_P048.pdf"
    if pdf_path.exists():
        pdf_path.unlink()
    subprocess.run([
        str(soffice),
        "--headless",
        "--convert-to", "pdf",
        "--outdir", str(OUT_DIR),
        str(docx_path),
    ], check=True, timeout=180)
    return pdf_path


def find_page_numbers(pdf_path):
    reader = PdfReader(str(pdf_path))
    text_by_page = []
    for page in reader.pages:
        text_by_page.append((page.extract_text() or "").replace("\n", " "))
    main_pdf_start = next(
        (
            i + 1
            for i, text in enumerate(text_by_page)
            if i >= 9 and "CHAPTER 1" in text.upper()
            and "INTRODUCTION" in text.upper()
        ),
        11,
    )
    main_page_offset = main_pdf_start - 1

    def main_page(pdf_page):
        if pdf_page == "—":
            return "—"
        return str(max(1, int(pdf_page) - main_page_offset))

    table_pages = {}
    figure_pages = {}
    toc_pages = {}

    table_titles = [
        "Table 3.1", "Table 3.2", "Table 3.3", "Table 4.1",
        "Table 5.1", "Table 5.2", "Table 6.1", "Table 6.2",
    ]
    figure_titles = [
        "Figure 4.1", "Figure 4.2", "Figure 4.3", "Figure 4.4",
        "Figure 4.5", "Figure 4.6", "Figure 5.1", "Figure 5.2",
        "Figure 5.3", "Figure 5.4", "Figure 5.5", "Figure 5.6",
        "Figure 5.7", "Figure 5.8", "Figure 5.9",
    ]
    for title in table_titles:
        pdf_page = next(
            (
                i + 1
                for i, text in enumerate(text_by_page)
                if i + 1 >= main_pdf_start and title.lower() in text.lower()
            ),
            "—",
        )
        table_pages[title] = main_page(pdf_page)
    for title in figure_titles:
        pdf_page = next(
            (
                i + 1
                for i, text in enumerate(text_by_page)
                if i + 1 >= main_pdf_start and title.lower() in text.lower()
            ),
            "—",
        )
        figure_pages[title] = main_page(pdf_page)
    toc_titles = [
        "CHAPTER 1 — INTRODUCTION", "1.1 Objective", "1.2 Need of Project",
        "CHAPTER 2 — FEASIBILITY STUDY", "CHAPTER 3 — REQUIREMENTS",
        "CHAPTER 4 — DESIGN", "CHAPTER 5 — GUI", "CHAPTER 6 — CODING",
        "CHAPTER 7 — CONCLUSION AND FUTURE SCOPE", "REFERENCES",
    ]
    for title in toc_titles:
        pdf_page = next(
            (
                i + 1
                for i, text in enumerate(text_by_page)
                if i + 1 >= main_pdf_start and title.lower() in text.lower()
            ),
            "—",
        )
        toc_pages[title] = main_page(pdf_page)
    return len(reader.pages), toc_pages, table_pages, figure_pages


def main():
    for output in (
        OUT_DIR / "MCA_Mini_Project_Report_P048.docx",
        OUT_DIR / "MCA_Mini_Project_Report_P048.pdf",
    ):
        if output.exists():
            output.unlink()
    create_diagrams()
    first_doc = build_report()
    first_pdf = convert_to_pdf(first_doc)
    page_count, toc_pages, table_pages, figure_pages = find_page_numbers(first_pdf)
    build_report(toc_pages=toc_pages, table_pages=table_pages, figure_pages=figure_pages)
    final_pdf = convert_to_pdf(OUT_DIR / "MCA_Mini_Project_Report_P048.docx")
    final_count, _, _, _ = find_page_numbers(final_pdf)
    print("DOCX:", OUT_DIR / "MCA_Mini_Project_Report_P048.docx")
    print("PDF:", final_pdf)
    print("Initial pages:", page_count)
    print("Final pages:", final_count)


if __name__ == "__main__":
    main()
