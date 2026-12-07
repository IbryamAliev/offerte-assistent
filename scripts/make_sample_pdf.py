"""Builds the sample customer PDF in app/seed (an invented customer asking for several rooms)."""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1] / "app" / "seed" / "aanvraag-testhuis.pdf"
LINES = [
    ("Helvetica-Bold", 16, "Aanvraag offerte: opknappen benedenverdieping"),
    ("Helvetica", 10.5, "Van: Familie Testhuis"),
    ("Helvetica", 10.5, "Adres: Proefplein 12, Voorbeeldstad"),
    None,
    ("Helvetica", 10.5, "Geachte heer, mevrouw,"),
    ("Helvetica", 10.5, "Graag ontvangen wij een offerte voor het volgende werk:"),
    None,
    ("Helvetica-Bold", 11.5, "Woonkamer"),
    ("Helvetica", 10.5, "Wanden stucen: 48,5 m²"),
    ("Helvetica", 10.5, "Plafond stucen: 26 m²"),
    None,
    ("Helvetica-Bold", 11.5, "Slaapkamer"),
    ("Helvetica", 10.5, "Wanden stucen: 36 m²"),
    ("Helvetica", 10.5, "Plafond stucen: 14,5 m²"),
    None,
    ("Helvetica-Bold", 11.5, "Keuken"),
    ("Helvetica", 10.5, "Wanden schilderen: 22 m²"),
    ("Helvetica", 10.5, "Plafond schilderen: 9,5 m²"),
    ("Helvetica", 10.5, "Kozijnen schilderen: 4 stuks"),
    None,
    ("Helvetica", 10.5, "Het werk kan worden uitgevoerd tussen 6 en 24 april 2027."),
    None,
    ("Helvetica", 10.5, "Met vriendelijke groet,"),
    ("Helvetica", 10.5, "Familie Testhuis"),
]

c = canvas.Canvas(str(OUT), pagesize=A4, invariant=1)
c.setTitle("Aanvraag offerte (verzonnen voorbeeld)")
y = A4[1] - 30 * mm
for line in LINES:
    if line is None:
        y -= 5 * mm
        continue
    font, size, text = line
    c.setFont(font, size)
    c.drawString(25 * mm, y, text)
    y -= size * 1.55
c.save()
print(OUT)
