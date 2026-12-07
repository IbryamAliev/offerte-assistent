"""The quote as a PDF, in Dutch. Works from the approved copy of a quote, so it never recalculates."""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle

FONTS = Path(__file__).parent / "fonts"
for name, file in (("Sofia", "sofia-sans-400"), ("Sofia-Bold", "sofia-sans-700"), ("Sofia-Head", "sofia-sans-condensed-800")):
    pdfmetrics.registerFont(TTFont(name, str(FONTS / f"{file}.ttf")))

INK, GREY, LINE, GREEN = HexColor("#17211D"), HexColor("#5C6963"), HexColor("#CBD2CE"), HexColor("#16402F")
MONTHS = "januari februari maart april mei juni juli augustus september oktober november december".split()
UNITS = {"m2": "m²", "m1": "m¹", "stuk": "stuks", "uur": "uur", "keer": "×"}
MARGIN = 20 * mm
WIDTH = A4[0] - 2 * MARGIN


def euro(amount: str) -> str:
    whole, cents = amount.split(".")
    return f"€ {int(whole):,}".replace(",", ".") + f",{cents}"


def quantity(amount: str) -> str:
    whole, frac = amount.split(".")
    frac = frac.rstrip("0")
    return f"{int(whole):,}".replace(",", ".") + (f",{frac}" if frac else "")


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def _style(name="Sofia", size=9.5, color=INK, leading=None, **kw):
    return ParagraphStyle(name + str(size), fontName=name, fontSize=size, leading=leading or size * 1.45, textColor=color, **kw)


BODY, SMALL = _style(), _style(size=8.5, color=GREY)
BOLD, LABEL = _style("Sofia-Bold"), _style("Sofia-Bold", 8.5, GREY)
RIGHT, RIGHT_BOLD = _style(alignment=TA_RIGHT), _style("Sofia-Bold", alignment=TA_RIGHT)


def _p(text: str, style=BODY) -> Paragraph:
    return Paragraph(escape(text), style)


def _unit(line: dict) -> str:
    if line["unit"] == "stuk" and line["qty"] == "1.00":
        return "stuk"
    return UNITS[line["unit"]]


def quote_pdf(q: dict) -> bytes:
    company, buffer = q["company"], io.BytesIO()

    def page(c, doc):
        w, h = A4
        c.setFillColor(GREEN)
        c.rect(0, h - 27 * mm, w, 27 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Sofia-Head", 21)
        c.drawString(MARGIN, h - 15.8 * mm, company["name"])
        c.setFont("Sofia", 8.5)
        for i, row in enumerate([f"{company['street']}, {company['city']}", f"{company['phone']}  ·  {company['email']}"]):
            c.drawRightString(w - MARGIN, h - 12.6 * mm - i * 4.4 * mm, row)
        c.setFillColor(GREY)
        c.setFont("Sofia", 7.5)
        c.drawString(MARGIN, 11 * mm, f"KvK {company['kvk']}  ·  Btw {company['btw']}  ·  Voorbeeld: bedrijf, klant en prijzen zijn verzonnen.")
        c.drawRightString(w - MARGIN, 11 * mm, f"Offerte {q['number']}  ·  pagina {doc.page}")

    doc = BaseDocTemplate(buffer, pagesize=A4, title=f"Offerte {q['number']}", author=company["name"])
    frame = Frame(MARGIN, 18 * mm, WIDTH, A4[1] - 27 * mm - 18 * mm - 11 * mm, 0, 0, 0, 0)
    doc.addPageTemplates(PageTemplate(frames=[frame], onPage=page))

    customer = [_p(q["customer_name"], BOLD)] + [_p(v) for v in (q["address"], q["contact"]) if v]
    meta = Table([[_p(k, SMALL), _p(v, RIGHT)] for k, v in (
        ("Offertenummer", q["number"]), ("Datum", long_date(q["date"])), ("Geldig tot en met", long_date(q["valid_until"])))],
        colWidths=[34 * mm, 38 * mm], style=[("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                                             ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)])
    flat = TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                       ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
    story = [
        Paragraph("Offerte", _style("Sofia-Head", 32, GREEN, 34)), Spacer(1, 5 * mm),
        Table([[customer, meta]], colWidths=[WIDTH - 72 * mm, 72 * mm], style=flat), Spacer(1, 9 * mm),
        _p(f"Beste {q['customer_name']},"), Spacer(1, 1.5 * mm),
        _p("Bedankt voor uw aanvraag. Graag doen wij u hieronder een prijsopgave voor het gevraagde werk."), Spacer(1, 6 * mm),
    ]

    rows = [[_p("Omschrijving", LABEL)] + [_p(t, _style("Sofia-Bold", 8.5, GREY, alignment=TA_RIGHT)) for t in ("Aantal", "Prijs", "Btw", "Bedrag")]]
    for line in q["lines"]:
        name = escape(line["name_nl"])
        if line["room"]:
            name += f' <font color="#5C6963">({escape(line["room"])})</font>'
        rows.append([Paragraph(name, BODY), _p(f"{quantity(line['qty'])} {_unit(line)}", RIGHT), _p(euro(line["unit_price"]), RIGHT),
                     _p(f"{line['vat']}%", RIGHT), _p(euro(line["amount"]), RIGHT)])
    story.append(Table(rows, repeatRows=1, colWidths=[WIDTH - 108 * mm, 28 * mm, 28 * mm, 18 * mm, 34 * mm], style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE)])))

    totals = [[_p("Totaal exclusief btw"), _p(euro(q["totals"]["net"]), RIGHT)]]
    totals += [[_p(f"Btw {v['rate']}% over {euro(v['base'])}"), _p(euro(v["amount"]), RIGHT)] for v in q["totals"]["vat"]]
    totals.append([Paragraph("Totaal inclusief btw", _style("Sofia-Bold", 11, white)),
                   Paragraph(euro(q["totals"]["gross"]), _style("Sofia-Bold", 13, white, 16, alignment=TA_RIGHT))])
    totals = Table(totals, colWidths=[52 * mm, 36 * mm], hAlign="RIGHT", style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 3 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 3 * mm),
        ("TOPPADDING", (0, 0), (-1, -2), 3), ("BOTTOMPADDING", (0, 0), (-1, -2), 3), ("TOPPADDING", (0, -1), (-1, -1), 7),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8), ("BACKGROUND", (0, -1), (-1, -1), GREEN)]))
    timing = [_p("Gewenste uitvoering", LABEL), _p(q["timing"])] if q["timing"] else []
    sign = Table([[_p(t, SMALL) for t in ("Naam", "Datum", "Handtekening")]], colWidths=[WIDTH / 3] * 3, rowHeights=[17 * mm], style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.5, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5 * mm), ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm)]))
    story += [
        Spacer(1, 4 * mm),
        KeepTogether([
            Table([[timing, totals]], colWidths=[WIDTH - 88 * mm, 88 * mm], style=flat), Spacer(1, 9 * mm),
            _p("De hoeveelheden komen uit uw aanvraag. Wijken ze af na het inmeten, dan passen wij de offerte in overleg aan.", SMALL),
            _p(f"Deze offerte is geldig tot en met {long_date(q['valid_until'])}.", SMALL), Spacer(1, 7 * mm),
            _p("Voor akkoord", BOLD), Spacer(1, 2 * mm), sign,
        ]),
    ]
    doc.build(story)
    return buffer.getvalue()
