"""Génère la présentation PowerPoint de synthèse à partir des graphiques
et captures déjà produits (make_charts.py + captures Playwright du dashboard)."""

from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

ROOT = Path(__file__).resolve().parent
CHARTS = ROOT / "charts"
SHOTS = ROOT / "screenshots_crop"

GREEN = RGBColor(0x14, 0x53, 0x2D)
LIGHT_GREEN = RGBColor(0xEA, 0xF3, 0xEC)
ORANGE = RGBColor(0xC9, 0x8A, 0x1F)
DARK = RGBColor(0x1F, 0x24, 0x30)
GREY = RGBColor(0x66, 0x77, 0x77)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = prs.slide_width, prs.slide_height


def add_slide():
    return prs.slides.add_slide(BLANK)


def set_bg(slide, color=WHITE):
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = color


def textbox(slide, l, t, w, h, text, size=14, color=DARK, bold=False, align=PP_ALIGN.LEFT,
            font="Segoe UI", italic=False, line_spacing=1.15):
    tb = slide.shapes.add_textbox(l, t, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = font
    return tb


def bullets(slide, l, t, w, h, items, size=13.5, color=DARK, bold_lead=True, gap=6, font="Segoe UI"):
    tb = slide.shapes.add_textbox(l, t, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.2
        if isinstance(item, tuple):
            lead, rest = item
            r1 = p.add_run()
            r1.text = "▪ " + lead
            r1.font.bold = True
            r1.font.size = Pt(size)
            r1.font.color.rgb = GREEN
            r1.font.name = font
            r2 = p.add_run()
            r2.text = rest
            r2.font.size = Pt(size)
            r2.font.color.rgb = color
            r2.font.name = font
        else:
            r1 = p.add_run()
            r1.text = "▪ " + item
            r1.font.size = Pt(size)
            r1.font.color.rgb = color
            r1.font.name = font
    return tb


def header(slide, kicker, title):
    textbox(slide, Inches(0.6), Inches(0.28), Inches(11), Inches(0.35), kicker,
            size=12, color=RGBColor(0x4A, 0x7C, 0x59), bold=True)
    textbox(slide, Inches(0.6), Inches(0.58), Inches(11.5), Inches(0.6), title,
            size=26, color=GREEN, bold=True)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(1.18), Inches(12.1), Pt(2.2))
    line.fill.solid()
    line.fill.fore_color.rgb = GREEN
    line.line.fill.background()


def picture_fit(slide, path, l, t, max_w, max_h):
    im = Image.open(path)
    iw, ih = im.size
    ratio = min(max_w / iw, max_h / ih)
    w, h = int(iw * ratio), int(ih * ratio)
    x = l + (max_w - w) // 2
    y = t + (max_h - h) // 2
    slide.shapes.add_picture(str(path), x, y, width=w, height=h)


def footer(slide, n, on_dark=False):
    c = RGBColor(0xCF, 0xE3, 0xD4) if on_dark else GREY
    textbox(slide, Inches(0.6), Inches(7.12), Inches(6), Inches(0.3),
            "Produits & services bancaires RDC — analyse comparative", size=8.5, color=c)
    textbox(slide, Inches(12.0), Inches(7.12), Inches(0.8), Inches(0.3), str(n),
            size=8.5, color=c, align=PP_ALIGN.RIGHT)


# ===========================================================================
# 1. Titre
# ===========================================================================
s = add_slide()
set_bg(s, GREEN)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(4.55), SW, Inches(0.06))
band.fill.solid(); band.fill.fore_color.rgb = RGBColor(0x4A, 0x7C, 0x59); band.line.fill.background()
textbox(s, Inches(0.9), Inches(2.7), Inches(11.5), Inches(0.4),
        "ANALYSE COMPARATIVE — SECTEUR BANCAIRE", size=14, color=RGBColor(0xB7, 0xD9, 0xC2), bold=True)
textbox(s, Inches(0.85), Inches(3.1), Inches(11.5), Inches(1.3),
        "Produits & services bancaires en RDC", size=40, color=WHITE, bold=True)
textbox(s, Inches(0.9), Inches(4.75), Inches(11), Inches(0.5),
        "15 banques comparées · 6 catégories de produits · 405 offres consolidées", size=16, color=WHITE)
textbox(s, Inches(0.9), Inches(6.6), Inches(11), Inches(0.5),
        "Août 2026  ·  Hypothèse de change : 1 USD = 2 300 CDF", size=11, color=RGBColor(0xCF, 0xE3, 0xD4))

# ===========================================================================
# 2. Méthodologie
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "MÉTHODOLOGIE", "Comment cette analyse a été construite")
bullets(s, Inches(0.7), Inches(1.55), Inches(11.8), Inches(4.8), [
    ("Source : ", "12 des 13 feuilles du classeur Excel source, nettoyées et normalisées "
     "(la feuille \"AUTRES\", collage brut non structuré, est exclue de cette version)."),
    ("Parsing robuste : ", "montants, taux et devises hétérogènes (\"10 $\", \"16 000 CDF ou l'équivalent "
     "en USD\", \"14–20% / an\", \"25$+4$ TVA\"...) parsés par des fonctions testées sur des exemples réels, "
     "jamais devinés silencieusement."),
    ("Devise : ", "priorité à la devise détectée dans le texte du montant lui-même plutôt qu'à la colonne "
     "\"Devise\" annoncée, pas toujours fiable — les écarts sont signalés, pas résolus par supposition."),
    ("15 banques canonicalisées : ", "les graphies multiples d'un même établissement (\"BOA\" / \"Bank of "
     "Africa (BOA)\"...) sont unifiées pour permettre des comparaisons inter-feuilles fiables."),
    ("33 cas ambigus signalés : ", "listés dans data/flags/a_verifier.csv et l'onglet dédié du dashboard — "
     "à relire avant de fonder une décision sur ces lignes précises."),
], size=15, gap=14)
footer(s, 2)

# ===========================================================================
# 3. Vue d'ensemble (screenshot)
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "DASHBOARD INTERACTIF", "Vue d'ensemble du catalogue")
picture_fit(s, SHOTS / "01_Vue_d'ensemble.png", Inches(0.6), Inches(1.4), Inches(12.1), Inches(5.5))
footer(s, 3)

# ===========================================================================
# 4. Comptes bancaires
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "COMPTES BANCAIRES", "Quel compte courant particulier choisir ?")
picture_fit(s, CHARTS / "01_comptes_cout_annee1.png", Inches(0.6), Inches(1.45), Inches(7.6), Inches(5.4))
bullets(s, Inches(8.4), Inches(1.6), Inches(4.3), Inches(5), [
    ("Moins cher : ", "Equity BCDC (\"Courant Libanga\") ≈ 1 $ la 1ère année."),
    ("Plus cher : ", "Solidaire Banque ≈ 560 $ la 1ère année."),
    ("Écart : ", "559 $ entre les deux extrêmes (segment Particulier)."),
    ("Accessibles : ", "Equity BCDC, UBA, Rawbank, First Bank DRC et TMB "
     "proposent un dépôt minimum à partir de 1 $."),
], size=13.5, gap=14)
footer(s, 4)

# ===========================================================================
# 5. Cartes bancaires
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "CARTES BANCAIRES", "La carte internationale la moins chère")
picture_fit(s, CHARTS / "02_cartes_debit_moins_cheres.png", Inches(0.6), Inches(1.45), Inches(7.6), Inches(5.4))
bullets(s, Inches(8.4), Inches(1.6), Inches(4.3), Inches(5), [
    ("Moins chères : ", "Ecobank Mastercard Standard et Rawbank Visa ACADEMIA, "
     "toutes deux à 15 $ à l'achat."),
    ("Carte locale gratuite : ", "une seule identifiée — Access Bank \"Mbote\"."),
    ("Frais ATM : ", "majoritairement exprimés en % du montant retiré — peu de "
     "cartes ont un frais fixe directement comparable."),
], size=13.5, gap=14)
footer(s, 5)

# ===========================================================================
# 6. Crédits particuliers
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "CRÉDITS PARTICULIERS", "Taux moyen par type de crédit")
picture_fit(s, CHARTS / "03_credits_pp_taux_par_type.png", Inches(0.5), Inches(1.4), Inches(12.3), Inches(5.5))
footer(s, 6)

# ===========================================================================
# 7. Prêt personnel - piège d'annualisation
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "CRÉDITS PARTICULIERS", "Prêt personnel — attention aux taux mensuels vs annuels")
picture_fit(s, CHARTS / "04_pret_personnel_annualise.png", Inches(0.6), Inches(1.45), Inches(7.6), Inches(5.4))
box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.4), Inches(1.6), Inches(4.3), Inches(4.6))
box.fill.solid(); box.fill.fore_color.rgb = RGBColor(0xFD, 0xF6, 0xEC)
box.line.color.rgb = ORANGE; box.line.width = Pt(1.2)
tf = box.text_frame; tf.word_wrap = True; tf.margin_left = Inches(0.2); tf.margin_top = Inches(0.2)
p = tf.paragraphs[0]
r = p.add_run(); r.text = "⚠ Piège de comparaison"; r.font.bold = True; r.font.size = Pt(14); r.font.color.rgb = ORANGE
p2 = tf.add_paragraph(); p2.space_before = Pt(8); p2.line_spacing = 1.25
r2 = p2.add_run()
r2.text = ("Equity BCDC affiche \"1,5–2,5 %\" — séduisant, mais exprimé PAR MOIS. "
           "Une fois annualisé (x12) : 18–30 %/an, l'une des offres les PLUS chères du panel.")
r2.font.size = Pt(12.5); r2.font.color.rgb = DARK
p3 = tf.add_paragraph(); p3.space_before = Pt(10); p3.line_spacing = 1.25
r3 = p3.add_run()
r3.text = "Banque la plus compétitive (taux annualisé) : Sofibanque, 12–20 %/an."
r3.font.bold = True; r3.font.size = Pt(13); r3.font.color.rgb = GREEN
footer(s, 7)

# ===========================================================================
# 8. Épargne & placement
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "ÉPARGNE & PLACEMENT", "Meilleur rendement sur dépôt à terme (USD)")
picture_fit(s, CHARTS / "05_placement_dat_usd.png", Inches(0.6), Inches(1.45), Inches(7.6), Inches(5.4))
bullets(s, Inches(8.4), Inches(1.6), Inches(4.3), Inches(5), [
    ("Meilleur rendement : ", "Sofibanque, jusqu'à 6 % en USD."),
    ("Suivent : ", "BGFI Bank (3,75–5,5 %) et Access Bank (2–5 %, taux échelonné "
     "par tranche de dépôt)."),
    ("Vigilance : ", "plusieurs banques indexent leur taux par tranche de montant "
     "et de durée — le taux max est un plafond annoncé, à confirmer au cas par cas."),
], size=13.5, gap=14)
footer(s, 8)

# ===========================================================================
# 9. Digital & réseau
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "DIGITAL & RÉSEAU", "Offre digitale et densité de DAB")
picture_fit(s, CHARTS / "06_score_digital.png", Inches(0.4), Inches(1.45), Inches(6.3), Inches(5.3))
picture_fit(s, CHARTS / "07_densite_dab_province.png", Inches(6.7), Inches(1.45), Inches(6.3), Inches(5.3))
footer(s, 9)

# ===========================================================================
# 10. Vision transversale
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "VISION TRANSVERSALE", "Les banques les plus complètes")
picture_fit(s, CHARTS / "08_completude_banques.png", Inches(0.6), Inches(1.45), Inches(7.6), Inches(5.4))
bullets(s, Inches(8.4), Inches(1.6), Inches(4.3), Inches(5), [
    ("6/6 catégories : ", "BOA, Ecobank, Rawbank."),
    ("5/6 catégories : ", "BGFI, First Bank DRC, Equity BCDC, Access Bank, TMB, Sofibanque."),
    ("Niches sous-exploitées : ", "une dizaine de cartes n'existent que chez une "
     "seule banque (AZUR, carte virtuelle, Visa Bomoko, cartes de fidélité...)."),
], size=13.5, gap=14)
footer(s, 10)

# ===========================================================================
# 11. Recommandations par profil
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "RECOMMANDATIONS", "Le bon choix selon le profil client")

personas = [
    ("🧑‍💼", "Jeune salarié / particulier", "Equity BCDC, TMB ou UBA (≈1 $ d'entrée). "
     "Vérifier le taux ANNUALISÉ avant tout crédit à la consommation."),
    ("🏢", "PME naissante", "BOA, TMB, Standard Bank, Citi Bank pour la palette de "
     "crédits la plus large. Equity BCDC pour un 1er compte pro à moindre coût (~20 $)."),
    ("🤝", "ONG", "BOA, Ecobank, Equity BCDC (dépôt ONG ≈100 $). Vérifier la "
     "couverture des transferts internationaux, critique pour ce segment."),
    ("🌍", "Client mobile / rural", "TMB ou Rawbank pour la couverture géographique "
     "(19–20 provinces). Hors grands centres, la présence de DAB prime sur le tarif."),
]
x0, y0, cw, ch, gap = Inches(0.6), Inches(1.55), Inches(5.9), Inches(2.55), Inches(0.25)
for i, (emoji, title, text) in enumerate(personas):
    col, row = i % 2, i // 2
    x = x0 + col * (cw + gap)
    y = y0 + row * (ch + gap)
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, cw, ch)
    box.fill.solid(); box.fill.fore_color.rgb = LIGHT_GREEN
    box.line.color.rgb = GREEN; box.line.width = Pt(0.75)
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.25); tf.margin_top = Inches(0.18); tf.margin_right = Inches(0.2)
    p = tf.paragraphs[0]
    r = p.add_run(); r.text = f"{emoji}  {title}"; r.font.bold = True; r.font.size = Pt(15); r.font.color.rgb = GREEN
    p2 = tf.add_paragraph(); p2.space_before = Pt(8); p2.line_spacing = 1.2
    r2 = p2.add_run(); r2.text = text; r2.font.size = Pt(12.5); r2.font.color.rgb = DARK
footer(s, 11)

# ===========================================================================
# 12. Limites
# ===========================================================================
s = add_slide(); set_bg(s)
header(s, "POINTS DE VIGILANCE", "Limites de l'analyse")
bullets(s, Inches(0.7), Inches(1.55), Inches(11.8), Inches(5), [
    ("Taux de change 1 USD = 2 300 CDF : ", "hypothèse figée pour les comparaisons "
     "inter-devises — à revérifier avec le taux du jour pour toute décision."),
    ("33 cas ambigus signalés, non résolus automatiquement : ", "devise incertaine, taux "
     "qui pourrait être un ratio de couverture, segment client atypique — voir "
     "data/flags/a_verifier.csv."),
    ("Périodicité des taux non uniforme : ", "mensuel vs annuel selon les banques — "
     "toujours vérifier avant de comparer deux offres."),
    ("Nomenclatures de crédit entreprise non alignées : ", "Equity BCDC, Ecobank et UBA "
     "utilisent leurs propres catégories, différentes des 8 autres banques."),
    ("Feuille \"AUTRES\" exclue : ", "grilles tarifaires collées de plusieurs banques sans "
     "structure commune — nécessite une validation manuelle avant tout traitement."),
], size=15, gap=16)
footer(s, 12)

# ===========================================================================
# 13. Merci / outils livrés
# ===========================================================================
s = add_slide(); set_bg(s, GREEN)
textbox(s, Inches(0.9), Inches(2.5), Inches(11.5), Inches(0.9), "Outils livrés", size=32, color=WHITE, bold=True)
bullets(s, Inches(0.95), Inches(3.5), Inches(11), Inches(3), [
    "Pipeline de nettoyage réutilisable (src/) + auto-tests de parsing",
    "13 CSV propres par thématique + table consolidée (data/processed/)",
    "Dashboard interactif Streamlit (streamlit run dashboard/app.py)",
    "Rapport de recommandations PDF + README PDF + cette présentation",
], size=15, color=WHITE)
for para in s.shapes[-1].text_frame.paragraphs:
    for run in para.runs:
        run.font.color.rgb = WHITE
footer(s, 13, on_dark=True)

out = ROOT / "Presentation_produits_bancaires_RDC.pptx"
prs.save(str(out))
print("PPTX généré:", out, out.stat().st_size, "bytes")
