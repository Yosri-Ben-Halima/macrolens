"""Génère le rapport PDF du projet MacroLens (version mise en page soignée, 10 pages maximum).

    uv run --no-project --with reportlab --with pillow python generer_rapport.py

Sources : dépôt Yosri-Ben-Halima/macrolens (README, render.yaml, packages/agent, docs/evidence, rapport QA du
2026-11-19) et captures de l'application en ligne (16/12/2026). Les chiffres d'évaluation sont repris tels quels
de ces documents.
"""

from pathlib import Path

from PIL import Image as PILImage
from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

ICI = Path(__file__).resolve().parent
IMAGES = ICI / "images"
SORTIE = ICI / "Rapport_MacroLens.pdf"
LOGO = IMAGES / "logo-mosef-rgba.png"
AUTEURS = ["Dina YENGUI", "Yosri BEN HALIMA"]
FORMATION = "Master 2 MoSEF · Data Science · École d'Économie de la Sorbonne"
UNIVERSITE = "Université Paris 1 Panthéon-Sorbonne"
APP_URL = "macrolens-app.onrender.com"
DEPOT_URL = "github.com/Yosri-Ben-Halima/macrolens"
DATE = "Décembre 2026"

# ----------------------------------------------------------------------------- polices et couleurs
POLICES = Path("C:/Windows/Fonts")
for nom, fichier in [("Corps", "calibri.ttf"), ("Corps-Gras", "calibrib.ttf"), ("Corps-Ital", "calibrii.ttf"),
                     ("Corps-GrasItal", "calibriz.ttf"), ("Corps-Leger", "calibril.ttf"),
                     ("Titre", "georgia.ttf"), ("Titre-Gras", "georgiab.ttf")]:  # fmt: skip
    pdfmetrics.registerFont(TTFont(nom, str(POLICES / fichier)))
pdfmetrics.registerFontFamily("Corps", normal="Corps", bold="Corps-Gras", italic="Corps-Ital",
                              boldItalic="Corps-GrasItal")  # fmt: skip

NUIT = colors.HexColor("#102A4C")  # bleu nuit (proche du logo MoSEF)
NUIT_2 = colors.HexColor("#1B3B66")
OR = colors.HexColor("#F2B92B")  # jaune du logo MoSEF
SARCELLE = colors.HexColor("#0E7C8C")
SARCELLE_CLAIR = colors.HexColor("#E4F3F5")
CIEL = colors.HexColor("#8FD0DA")
GRIS = colors.HexColor("#5F6B78")
GRIS_CLAIR = colors.HexColor("#F3F5F8")
LIGNE = colors.HexColor("#D8DEE6")
TEXTE = colors.HexColor("#1E2933")
BLANC = colors.white
VERT = colors.HexColor("#2E8B57")
ROUGE = colors.HexColor("#C0392B")

MARGE = 2.2 * cm
LARGEUR = A4[0] - 2 * MARGE  # 16,6 cm

# ----------------------------------------------------------------------------- styles
S = {
    "corps": ParagraphStyle("corps", fontName="Corps", fontSize=10.6, leading=15.2, textColor=TEXTE,
                            alignment=TA_JUSTIFY, spaceAfter=7),
    "intro": ParagraphStyle("intro", fontName="Corps", fontSize=11.5, leading=16.5, textColor=NUIT_2,
                            alignment=TA_JUSTIFY, spaceAfter=9),
    "puce": ParagraphStyle("puce", fontName="Corps", fontSize=10.6, leading=14.6, textColor=TEXTE,
                           leftIndent=15, bulletIndent=3, spaceAfter=4, bulletColor=SARCELLE,
                           bulletFontName="Corps-Gras"),
    "h1": ParagraphStyle("h1", fontName="Titre-Gras", fontSize=20, leading=25, textColor=NUIT, spaceAfter=2),
    "h2": ParagraphStyle("h2", fontName="Titre-Gras", fontSize=12.8, leading=17, textColor=SARCELLE,
                         spaceBefore=9, spaceAfter=5),
    "legende": ParagraphStyle("legende", fontName="Corps-Ital", fontSize=9, leading=12, textColor=GRIS,
                              alignment=TA_CENTER, spaceBefore=4, spaceAfter=10),
    "cellule": ParagraphStyle("cellule", fontName="Corps", fontSize=9.4, leading=12.4, textColor=TEXTE),
    "cellule_tete": ParagraphStyle("cellule_tete", fontName="Corps-Gras", fontSize=9.4, leading=12.4,
                                   textColor=BLANC),
    "encadre": ParagraphStyle("encadre", fontName="Corps", fontSize=10.8, leading=15.5, textColor=NUIT),
    "chiffre": ParagraphStyle("chiffre", fontName="Titre-Gras", fontSize=22, leading=26, textColor=NUIT,
                              alignment=TA_CENTER),
    "chiffre_leg": ParagraphStyle("chiffre_leg", fontName="Corps", fontSize=9, leading=11.5, textColor=GRIS,
                                  alignment=TA_CENTER),
    "carte_titre": ParagraphStyle("carte_titre", fontName="Titre-Gras", fontSize=11.5, leading=14, textColor=NUIT,
                                  spaceAfter=3),
    "carte": ParagraphStyle("carte", fontName="Corps", fontSize=9.6, leading=12.8, textColor=TEXTE),
}  # fmt: skip


def p(texte, style="corps"):
    return Paragraph(texte, S[style])


def puces(items):
    return [Paragraph(t, S["puce"], bulletText="■") for t in items]


class TitreSection(Flowable):
    """Titre de partie : grand numéro doré, titre, filet sarcelle. Déclare une entrée de sommaire."""

    def __init__(self, numero, texte):
        super().__init__()
        self.numero, self.texte = numero, texte
        self.toc_niveau = 0

    def getPlainText(self):
        return f"{self.numero}. {self.texte}"

    def wrap(self, aw, ah):
        self.width = aw
        return aw, 1.55 * cm

    def draw(self):
        c = self.canv
        c.setFillColor(OR)
        c.setFont("Titre-Gras", 30)
        c.drawString(0, 0.42 * cm, f"{self.numero:02d}")
        c.setFillColor(NUIT)
        c.setFont("Titre-Gras", 20)
        c.drawString(1.75 * cm, 0.5 * cm, self.texte)
        c.setStrokeColor(SARCELLE)
        c.setLineWidth(1.4)
        c.line(1.75 * cm, 0.22 * cm, 1.75 * cm + 3.2 * cm, 0.22 * cm)
        c.setStrokeColor(LIGNE)
        c.setLineWidth(0.6)
        c.line(1.75 * cm + 3.2 * cm, 0.22 * cm, self.width, 0.22 * cm)


def section(numero, texte):
    return [TitreSection(numero, texte), Spacer(1, 8)]


def sous_titre(texte):
    return Paragraph(texte, S["h2"])


def tableau(lignes, largeurs, entete=True):
    donnees = [[Paragraph(str(c), S["cellule_tete" if (entete and i == 0) else "cellule"]) for c in ligne]
               for i, ligne in enumerate(lignes)]  # fmt: skip
    t = Table(donnees, colWidths=largeurs, repeatRows=1 if entete else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LIGNE),
             ("TOPPADDING", (0, 0), (-1, -1), 5.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
             ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7)]  # fmt: skip
    if entete:
        style += [("BACKGROUND", (0, 0), (-1, 0), NUIT), ("LINEBELOW", (0, 0), (-1, 0), 2, OR)]
    for i in range(1 if entete else 0, len(lignes)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), GRIS_CLAIR))
    t.setStyle(TableStyle(style))
    return t


def encadre(texte, fond=SARCELLE_CLAIR, barre=SARCELLE):
    t = Table([["", Paragraph(texte, S["encadre"])]], colWidths=[0.18 * cm, LARGEUR - 0.18 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), barre), ("BACKGROUND", (1, 0), (1, 0), fond),
                           ("LEFTPADDING", (1, 0), (1, 0), 13), ("RIGHTPADDING", (1, 0), (1, 0), 13),
                           ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                           ("LEFTPADDING", (0, 0), (0, 0), 0), ("RIGHTPADDING", (0, 0), (0, 0), 0)]))  # fmt: skip
    return t


def chiffres_cles(items):
    n = len(items)
    cellules = [[Paragraph(g, S["chiffre"]), Spacer(1, 3), Paragraph(lg, S["chiffre_leg"])] for g, lg in items]
    larg = (LARGEUR - (n - 1) * 0.3 * cm) / n
    lignes, largeurs = [], []
    for i, cel in enumerate(cellules):
        lignes.append(cel)
        largeurs.append(larg)
        if i < n - 1:
            lignes.append("")
            largeurs.append(0.3 * cm)
    t = Table([lignes], colWidths=largeurs)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 11),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 11)]  # fmt: skip
    for i in range(0, 2 * n - 1, 2):
        style += [("BACKGROUND", (i, 0), (i, 0), GRIS_CLAIR), ("LINEABOVE", (i, 0), (i, 0), 2.5, OR)]
    t.setStyle(TableStyle(style))
    return t


def cartes(items, colonnes=2):
    """Grille de cartes (titre + texte) avec un liseré sarcelle à gauche."""
    larg = (LARGEUR - (colonnes - 1) * 0.35 * cm) / colonnes
    cel = [[Paragraph(t, S["carte_titre"]), Paragraph(x, S["carte"])] for t, x in items]
    lignes = []
    for i in range(0, len(cel), colonnes):
        rang = []
        for j in range(colonnes):
            rang.append(cel[i + j] if i + j < len(cel) else "")
            if j < colonnes - 1:
                rang.append("")
        lignes.append(rang)
    largeurs = []
    for j in range(colonnes):
        largeurs.append(larg)
        if j < colonnes - 1:
            largeurs.append(0.35 * cm)
    t = Table(lignes, colWidths=largeurs)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 9),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 10),
             ("RIGHTPADDING", (0, 0), (-1, -1), 9)]  # fmt: skip
    for r in range(len(lignes)):
        for j in range(0, 2 * colonnes - 1, 2):
            if lignes[r][j] != "":
                style += [("BACKGROUND", (j, r), (j, r), GRIS_CLAIR), ("LINEBEFORE", (j, r), (j, r), 2.5, SARCELLE)]
        if r < len(lignes) - 1:
            style.append(("BOTTOMPADDING", (0, r), (-1, r), 12))
    t.setStyle(TableStyle(style))
    return t


def capture(fichier, legende, largeur=LARGEUR):
    chemin = IMAGES / fichier
    w, h = PILImage.open(chemin).size
    img = Image(str(chemin), width=largeur, height=largeur * h / w)
    cadre = Table([[img]], colWidths=[largeur])
    cadre.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, LIGNE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))  # fmt: skip
    return KeepTogether([cadre, p(legende, "legende")])


# ----------------------------------------------------------------------------- schémas vectoriels
def boite(d, x, y, w, h, titre, lignes=(), fond=BLANC, bord=NUIT, couleur_titre=NUIT, taille=9.5):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fond, strokeColor=bord, strokeWidth=1))
    total = 1 + len(lignes)
    y0 = y + h / 2 + (total - 1) * 5.6 - 3
    d.add(String(x + w / 2, y0, titre, fontName="Corps-Gras", fontSize=taille, fillColor=couleur_titre,
                 textAnchor="middle"))  # fmt: skip
    for i, ligne in enumerate(lignes):
        d.add(String(x + w / 2, y0 - 11.5 * (i + 1), ligne, fontName="Corps", fontSize=8.2,
                     fillColor=couleur_titre if fond in (NUIT, SARCELLE) else GRIS, textAnchor="middle"))  # fmt: skip


def fleche(d, x1, y1, x2, y2, couleur=SARCELLE, largeur=1.3):
    d.add(Line(x1, y1, x2, y2, strokeColor=couleur, strokeWidth=largeur))
    import math

    a = math.atan2(y2 - y1, x2 - x1)
    t = 6.5
    pts = [x2, y2, x2 - t * math.cos(a - 0.4), y2 - t * math.sin(a - 0.4), x2 - t * math.cos(a + 0.4),
           y2 - t * math.sin(a + 0.4)]  # fmt: skip
    d.add(Polygon(pts, fillColor=couleur, strokeColor=couleur, strokeWidth=0.5))


def etiquette(d, x, y, texte, taille=7.8, couleur=GRIS, ancre="middle"):
    d.add(String(x, y, texte, fontName="Corps-Ital", fontSize=taille, fillColor=couleur, textAnchor=ancre))


def schema_architecture():
    W, H = LARGEUR, 12.4 * cm
    d = Drawing(W, H)
    # bandeau utilisateur
    boite(d, W / 2 - 3.2 * cm, H - 1.25 * cm, 6.4 * cm, 1.0 * cm, "Utilisateur (navigateur web)", fond=OR,
          bord=OR, couleur_titre=NUIT, taille=10)  # fmt: skip
    # interface
    boite(d, 0.3 * cm, H - 3.35 * cm, W - 0.6 * cm, 1.5 * cm, "Interface : React · TypeScript · Vite",
          ["Overview   ·   Explore   ·   Data Foundry   ·   panneau Ask      —      graphiques Lightweight Charts et Vega"],
          fond=NUIT, bord=NUIT, couleur_titre=BLANC, taille=10.5)  # fmt: skip
    fleche(d, W / 2, H - 1.25 * cm, W / 2, H - 1.85 * cm)
    # API
    boite(d, 0.3 * cm, H - 5.15 * cm, W - 0.6 * cm, 1.2 * cm, "API FastAPI  (/api/v1)",
          ["validation des requêtes · réponses d'Ask diffusées en continu · clés d'API uniquement côté serveur"],
          fond=SARCELLE_CLAIR, bord=SARCELLE, taille=10.5)  # fmt: skip
    fleche(d, W / 2, H - 3.35 * cm, W / 2, H - 3.95 * cm)
    # trois services
    lw = (W - 0.6 * cm - 2 * 0.4 * cm) / 3
    ys, hs = H - 8.0 * cm, 2.25 * cm
    xs = [0.3 * cm + i * (lw + 0.4 * cm) for i in range(3)]
    boite(d, xs[0], ys, lw, hs, "Service de données", ["catalogue d'indicateurs", "instantanés vérifiés",
          "(empreinte, date, source)", "rafraîchissement automatique"])  # fmt: skip
    boite(d, xs[1], ys, lw, hs, "Assistant Ask", ["outils en lecture seule", "faits calculés par le serveur",
          "vérification des affirmations", "réponse avec preuves"], bord=SARCELLE)  # fmt: skip
    boite(d, xs[2], ys, lw, hs, "Data Foundry", ["recette de variables", "contrôle de faisabilité",
          "aucune interpolation", "export CSV / Parquet"])  # fmt: skip
    for x in xs:
        fleche(d, x + lw / 2, H - 5.15 * cm, x + lw / 2, ys + hs)
    fleche(d, xs[1], ys + hs / 2, xs[0] + lw, ys + hs / 2, couleur=GRIS, largeur=1)
    fleche(d, xs[2], ys + hs / 2, xs[1] + lw, ys + hs / 2, couleur=GRIS, largeur=1)
    etiquette(d, xs[1] - 0.2 * cm, ys + hs / 2 + 4, "lit", ancre="middle")
    etiquette(d, xs[2] - 0.2 * cm, ys + hs / 2 + 4, "lit", ancre="middle")
    # fournisseurs et LLM
    yb, hb = 1.85 * cm, 1.45 * cm
    boite(d, xs[0], yb, lw, hb, "Sources officielles", ["Banque mondiale · BCE · OCDE"], fond=GRIS_CLAIR,
          bord=LIGNE)  # fmt: skip
    boite(d, xs[1], yb, lw, hb, "Modèle de langage (OpenRouter)", ["rédige à partir des faits", "ne calcule rien"],
          fond=GRIS_CLAIR, bord=LIGNE)  # fmt: skip
    fleche(d, xs[0] + lw / 2, yb + hb, xs[0] + lw / 2, ys, couleur=GRIS, largeur=1)
    fleche(d, xs[1] + lw / 2, ys, xs[1] + lw / 2, yb + hb, couleur=GRIS, largeur=1)
    etiquette(d, xs[0] + lw / 2 + 0.15 * cm, yb + hb + 0.35 * cm, "API publiques", ancre="start")
    etiquette(d, xs[1] + lw / 2 + 0.15 * cm, yb + hb + 0.35 * cm, "faits vérifiés → texte", ancre="start")
    # déploiement
    boite(d, xs[2], yb, lw, hb, "Déploiement", ["GitHub Actions → Docker → Render"], fond=GRIS_CLAIR, bord=LIGNE)
    d.add(Rect(0.3 * cm, 0.05 * cm, W - 0.6 * cm, 1.3 * cm, rx=5, ry=5, fillColor=BLANC, strokeColor=LIGNE,
               strokeWidth=0.8, strokeDashArray=[3, 2]))  # fmt: skip
    d.add(String(0.65 * cm, 0.82 * cm, "Deux services en ligne, mis à jour seulement si tous les tests passent",
                 fontName="Corps-Gras", fontSize=8.6, fillColor=NUIT))  # fmt: skip
    d.add(String(0.65 * cm, 0.37 * cm, "macrolens-app : branche main, Claude Sonnet 5.5     ·     dev-macrolens : "
                 "branche dev, Nemotron 3 Ultra", fontName="Corps", fontSize=8.2, fillColor=GRIS))  # fmt: skip
    return d


def schema_assistant():
    W, H = LARGEUR, 4.6 * cm
    d = Drawing(W, H)
    etapes = [("1. Question", ["+ contexte de", "l'écran : pays,", "période, graphique"], GRIS_CLAIR, NUIT),
              ("2. Choix d'outils", ["le modèle choisit", "des outils", "enregistrés"], GRIS_CLAIR, NUIT),
              ("3. Calcul", ["le serveur calcule", "les faits sur les", "données officielles"], NUIT, BLANC),
              ("4. Rédaction", ["le modèle rédige", "à partir", "des faits"], GRIS_CLAIR, NUIT),
              ("5. Vérification", ["chaque chiffre", "et comparaison", "est contrôlé"], SARCELLE, BLANC),
              ("6. Réponse", ["sourcée, avec", "des preuves", "consultables"], OR, NUIT)]  # fmt: skip
    n, ecart = len(etapes), 0.32 * cm
    bw = (W - (n - 1) * ecart) / n
    by, bh = 1.25 * cm, 2.75 * cm
    for i, (t, lignes, fond, coul) in enumerate(etapes):
        x = i * (bw + ecart)
        d.add(Rect(x, by, bw, bh, rx=6, ry=6, fillColor=fond, strokeColor=fond if fond != GRIS_CLAIR else LIGNE,
                   strokeWidth=0.8))  # fmt: skip
        d.add(String(x + bw / 2, by + bh - 0.65 * cm, t, fontName="Corps-Gras", fontSize=9.6, fillColor=coul,
                     textAnchor="middle"))  # fmt: skip
        for j, ligne in enumerate(lignes):
            d.add(String(x + bw / 2, by + bh - 1.25 * cm - j * 0.4 * cm, ligne, fontName="Corps", fontSize=8,
                         fillColor=coul if fond != GRIS_CLAIR else GRIS, textAnchor="middle"))  # fmt: skip
        if i < n - 1:
            fleche(d, x + bw + 0.03 * cm, by + bh / 2, x + bw + ecart - 0.02 * cm, by + bh / 2, largeur=1.2)
    # boucle d'échec
    x5 = 4 * (bw + ecart) + bw / 2
    x3 = 2 * (bw + ecart) + bw / 2
    d.add(PolyLine([x5, by, x5, 0.7 * cm, x3, 0.7 * cm], strokeColor=ROUGE, strokeWidth=1, strokeDashArray=[3, 2]))
    fleche(d, x3, 0.7 * cm, x3, by, couleur=ROUGE, largeur=1)
    etiquette(d, (x3 + x5) / 2, 0.12 * cm, "affirmation non vérifiée : correction, ou résultat partiel étiqueté",
              couleur=ROUGE)  # fmt: skip
    return d


def graphique_modeles():
    """Barres horizontales : taux de réussite des 3 modèles testés (36 réponses), avec le seuil de 90 %."""
    W, H = LARGEUR, 4.3 * cm
    d = Drawing(W, H)
    modeles = [("Claude Sonnet 5.5 (production)", 33, "≈ 0,024 $ · 12 s", NUIT),
               ("Nemotron 3 Ultra (développement)", 32, "≈ 0,0045 $ · 4,2 s", SARCELLE),
               ("gpt-oss-120b (écarté)", 27, "≈ 0,0007 $ · 6,6 s", colors.HexColor("#A7B1BD"))]  # fmt: skip
    x0, xmax = 5.4 * cm, W - 3.6 * cm
    larg = xmax - x0
    for i, (nom, ok, cout, coul) in enumerate(modeles):
        y = H - 1.15 * cm - i * 1.0 * cm
        d.add(String(x0 - 0.25 * cm, y + 0.17 * cm, nom, fontName="Corps-Gras", fontSize=9, fillColor=NUIT,
                     textAnchor="end"))  # fmt: skip
        d.add(Rect(x0, y, larg, 0.55 * cm, fillColor=GRIS_CLAIR, strokeColor=None))
        d.add(Rect(x0, y, larg * ok / 36, 0.55 * cm, fillColor=coul, strokeColor=None))
        d.add(String(x0 + larg * ok / 36 - 0.15 * cm, y + 0.17 * cm, f"{ok}/36 · {100 * ok / 36:.1f} %".replace(".", ","),
                     fontName="Corps-Gras", fontSize=8.6, fillColor=BLANC, textAnchor="end"))  # fmt: skip
        d.add(String(xmax + 0.2 * cm, y + 0.17 * cm, cout, fontName="Corps", fontSize=8.4, fillColor=GRIS))
    xs = x0 + larg * 0.9
    d.add(Line(xs, 0.25 * cm, xs, H - 0.3 * cm, strokeColor=ROUGE, strokeWidth=1, strokeDashArray=[3, 2]))
    d.add(String(xs, 0.0 * cm, "seuil d'acceptation : 90 %", fontName="Corps-Ital", fontSize=8, fillColor=ROUGE,
                 textAnchor="middle"))  # fmt: skip
    d.add(String(xmax + 0.2 * cm, H - 0.35 * cm, "coût · temps médian", fontName="Corps-Ital", fontSize=8,
                 fillColor=GRIS))  # fmt: skip
    return d


# ----------------------------------------------------------------------------- mise en page
class Rapport(BaseDocTemplate):
    def __init__(self, fichier):
        super().__init__(str(fichier), pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=2.45 * cm,
                         bottomMargin=2.1 * cm, title="MacroLens : rapport de projet", author=", ".join(AUTEURS),
                         subject="Problématique business et solution", creator=FORMATION)  # fmt: skip
        cadre = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="normal")
        self.addPageTemplates([PageTemplate("couverture", [cadre], onPage=self.page_couverture),
                               PageTemplate("contenu", [cadre], onPage=self.page_contenu)])  # fmt: skip

    def afterFlowable(self, f):
        if hasattr(f, "toc_niveau"):
            self.notify("TOCEntry", (f.toc_niveau, f.getPlainText(), self.page))

    @staticmethod
    def page_couverture(c, doc):
        w, h = A4
        c.saveState()
        haut = h * 0.60
        # fond bleu nuit en dégradé (bandes)
        for i in range(60):
            t = i / 59
            r, g, b = 0x10 + (0x1B - 0x10) * t, 0x2A + (0x3B - 0x2A) * t, 0x4C + (0x66 - 0x4C) * t
            c.setFillColorRGB(r / 255, g / 255, b / 255)
            c.rect(0, h - haut + haut * i / 60, w, haut / 60 + 1, fill=1, stroke=0)
        # courbes décoratives façon séries macroéconomiques
        import math

        for k, (coul, amp, dec, epais) in enumerate([("#2C5C8F", 1.0, 0.0, 1.2), ("#0E7C8C", 0.8, 1.3, 2.0),
                                                     ("#8FD0DA", 0.55, 2.4, 1.4)]):  # fmt: skip
            c.setStrokeColor(colors.HexColor(coul))
            c.setLineWidth(epais)
            chemin = c.beginPath()
            for j in range(0, 121):
                x = w * j / 120
                y = (h - haut + 0.9 * cm + k * 0.6 * cm + amp * 0.9 * cm * math.sin(j / 9 + dec)
                     + 0.35 * cm * math.sin(j / 3.7 + dec) + j * 0.012 * cm)  # fmt: skip
                chemin.moveTo(x, y) if j == 0 else chemin.lineTo(x, y)
            c.drawPath(chemin, stroke=1, fill=0)
        # points de données sur la courbe principale
        c.setFillColor(OR)
        for j in (18, 46, 74, 102):
            x = w * j / 120
            y = h - haut + 0.9 * cm + 0.6 * cm + 0.8 * 0.9 * cm * math.sin(j / 9 + 1.3) + 0.35 * cm * math.sin(
                j / 3.7 + 1.3) + j * 0.012 * cm
            c.circle(x, y, 2.6, fill=1, stroke=0)
        # logo dans une pastille blanche
        lx, ly, r = MARGE + 1.55 * cm, h - 3.15 * cm, 1.62 * cm
        c.setFillColor(BLANC)
        c.circle(lx, ly, r, fill=1, stroke=0)
        c.drawImage(str(LOGO), lx - 1.5 * cm, ly - 1.5 * cm, 3.0 * cm, 3.0 * cm, mask="auto")
        c.setFillColor(CIEL)
        c.setFont("Corps-Gras", 9.5)
        c.drawRightString(w - MARGE, h - 2.75 * cm, UNIVERSITE.upper())
        c.setFont("Corps", 9.5)
        c.drawRightString(w - MARGE, h - 3.25 * cm, FORMATION)
        # titre
        c.setFillColor(OR)
        c.setFont("Corps-Gras", 11)
        c.drawString(MARGE, h - 6.0 * cm, "RAPPORT DE PROJET")
        c.setFillColor(BLANC)
        c.setFont("Titre-Gras", 48)
        c.drawString(MARGE, h - 7.95 * cm, "MacroLens")
        c.setFillColor(OR)
        c.rect(MARGE, h - 8.55 * cm, 2.6 * cm, 0.11 * cm, fill=1, stroke=0)
        c.setFillColor(BLANC)
        c.setFont("Titre", 17)
        c.drawString(MARGE, h - 9.6 * cm, "Rendre les données macroéconomiques officielles")
        c.drawString(MARGE, h - 10.4 * cm, "exploitables, vérifiables et explicables")
        c.setFillColor(colors.HexColor("#C9DDEC"))
        c.setFont("Corps", 11.5)
        c.drawString(MARGE, h - 11.45 * cm, "Une application web d'exploration de données officielles, avec un assistant")
        c.drawString(MARGE, h - 12.05 * cm, "d'analyse dont chaque chiffre est calculé et vérifié par le serveur.")
        # partie basse
        yb = h - haut
        c.setFillColor(SARCELLE)
        c.setFont("Corps-Gras", 9.5)
        c.drawString(MARGE, yb - 1.9 * cm, "RÉALISÉ PAR")
        c.setFillColor(NUIT)
        c.setFont("Titre-Gras", 19)
        for i, nom in enumerate(AUTEURS):
            c.drawString(MARGE, yb - 2.95 * cm - i * 0.95 * cm, nom)
        c.setStrokeColor(LIGNE)
        c.setLineWidth(0.7)
        c.line(MARGE, yb - 5.6 * cm, w - MARGE, yb - 5.6 * cm)
        infos = [("Formation", FORMATION), ("Université", UNIVERSITE), ("Application", APP_URL),
                 ("Code source", DEPOT_URL), ("Date", DATE)]  # fmt: skip
        for i, (k, v) in enumerate(infos):
            y = yb - 6.5 * cm - i * 0.62 * cm
            c.setFillColor(SARCELLE)
            c.setFont("Corps-Gras", 10)
            c.drawString(MARGE, y, k.upper())
            c.setFillColor(TEXTE)
            c.setFont("Corps", 10.5)
            c.drawString(MARGE + 3.4 * cm, y, v)
        c.setFillColor(NUIT)
        c.rect(0, 0, w, 0.55 * cm, fill=1, stroke=0)
        c.setFillColor(OR)
        c.rect(0, 0.55 * cm, w, 0.08 * cm, fill=1, stroke=0)
        c.restoreState()

    @staticmethod
    def page_contenu(c, doc):
        w, h = A4
        c.saveState()
        # en-tête
        c.drawImage(str(LOGO), MARGE, h - 1.72 * cm, 0.95 * cm, 0.95 * cm, mask="auto")
        c.setFillColor(NUIT)
        c.setFont("Titre-Gras", 10)
        c.drawString(MARGE + 1.2 * cm, h - 1.17 * cm, "MacroLens")
        c.setFillColor(GRIS)
        c.setFont("Corps", 8.6)
        c.drawString(MARGE + 1.2 * cm, h - 1.55 * cm, "Rapport de projet · Master 2 MoSEF")
        c.drawRightString(w - MARGE, h - 1.36 * cm, "  ·  ".join(AUTEURS))
        c.setStrokeColor(OR)
        c.setLineWidth(1.2)
        c.line(MARGE, h - 1.92 * cm, MARGE + 1.6 * cm, h - 1.92 * cm)
        c.setStrokeColor(LIGNE)
        c.setLineWidth(0.5)
        c.line(MARGE + 1.6 * cm, h - 1.92 * cm, w - MARGE, h - 1.92 * cm)
        # pied de page
        c.setFillColor(GRIS)
        c.setFont("Corps", 8.2)
        c.drawString(MARGE, 1.05 * cm, f"{UNIVERSITE}  ·  École d'Économie de la Sorbonne  ·  {DATE}")
        c.setFillColor(NUIT)
        c.roundRect(w - MARGE - 1.0 * cm, 0.82 * cm, 1.0 * cm, 0.55 * cm, 0.27 * cm, fill=1, stroke=0)
        c.setFillColor(BLANC)
        c.setFont("Corps-Gras", 9)
        c.drawCentredString(w - MARGE - 0.5 * cm, 0.99 * cm, str(doc.page))
        c.restoreState()


# ============================================================================= contenu
H = [NextPageTemplate("contenu"), PageBreak()]

# ----------------------------------------------------------------------------- sommaire + résumé
H.append(Paragraph("Sommaire", ParagraphStyle("som", parent=S["h1"], spaceAfter=10)))
toc = TableOfContents()
toc.dotsMinLevel = 0
toc.levelStyles = [
    ParagraphStyle("toc1", fontName="Corps-Gras", fontSize=11, leading=17.5, textColor=NUIT, leftIndent=0),
    ParagraphStyle("toc2", fontName="Corps", fontSize=10, leading=14, textColor=GRIS, leftIndent=18),
]
H += [toc, Spacer(1, 16)]

H += section(1, "Résumé")
H.append(p(
    "Les données macroéconomiques officielles (croissance, inflation, chômage, taux, commerce extérieur) sont "
    "publiques et gratuites, mais restent difficiles à <b>exploiter</b> : dispersées entre plusieurs institutions, "
    "publiées dans des formats et à des fréquences différents, elles demandent du temps pour être interprétées. Les "
    "assistants d'IA généralistes offrent un raccourci, mais peuvent <b>inventer des chiffres</b> sans source, ce qui "
    "les rend inutilisables pour un analyste qui doit justifier chaque nombre.", "intro"))
H.append(p(
    "<b>MacroLens</b> réunit les séries officielles de la Banque mondiale, de la BCE et de l'OCDE, permet de les "
    "explorer, de les comparer et d'en extraire des jeux de données, conserve la trace de chaque source et de chaque "
    "calcul, et propose un assistant d'analyse, <i>Ask</i>, dont <b>chaque chiffre est calculé et vérifié par le "
    "serveur</b> avant d'être affiché."))
H += [Spacer(1, 6), chiffres_cles([("217", "pays et économies couverts"),
                                   ("91,7 %", "de cas réussis par l'assistant (33 / 36)"),
                                   ("0", "chiffre erroné affiché lors des évaluations"),
                                   ("0,025 $", "coût moyen d'une réponse (environ)")])]  # fmt: skip

# ----------------------------------------------------------------------------- 2. problématique
H += [Spacer(1, 10), CondPageBreak(3.5 * cm)] + section(2, "La problématique business")
H.append(p(
    "De nombreuses décisions reposent sur la situation économique d'un pays : une banque qui ajuste ses provisions "
    "pour risque de crédit selon les perspectives économiques (IFRS 9), une entreprise qui évalue un marché à "
    "l'export, un investisseur qui compare des économies, un enseignant qui illustre un cours. Les données existent "
    "et sont gratuites : le problème n'est pas l'accès à la donnée, mais le <b>coût de son exploitation</b>."))
H.append(sous_titre("2.1 Les utilisateurs visés"))
H.append(tableau([
    ["Profil", "Besoin", "Ce qui le freine aujourd'hui"],
    ["<b>Analyste</b> (banque, risque, conseil)", "Comparer des pays vite et justifier chaque chiffre",
     "Collecte manuelle sur plusieurs portails, retraitements dans un tableur, erreurs de copie"],
    ["<b>Étudiant ou enseignant</b>", "Comprendre une évolution et l'illustrer proprement",
     "Portails techniques, unités et définitions peu claires"],
    ["<b>Décideur non spécialiste</b>", "Une réponse claire à une question simple",
     "Ne sait pas où chercher ; ne peut pas vérifier une réponse d'IA"],
], [4.3 * cm, 5.3 * cm, 7.0 * cm]))  # fmt: skip
H.append(sous_titre("2.2 Les difficultés à résoudre"))
H.append(cartes([
    ("Dispersion", "Un portail, un format et des codes pays différents pour chaque institution."),
    ("Hétérogénéité", "Séries annuelles, trimestrielles ou mensuelles, unités différentes, historiques de longueurs "
                      "variables, années manquantes."),
    ("Traçabilité", "Une fois copiés dans un tableur, les chiffres perdent leur source et leur date."),
    ("Interprétation", "Lire une tendance, un point bas ou un écart entre pays demande du temps et de l'expertise."),
    ("Confiance dans l'IA", "Un seul chiffre faux affiché avec assurance suffit à disqualifier l'outil."),
    ("Coût", "Les terminaux professionnels sont chers ; le temps d'analyste l'est aussi."),
], colonnes=3))  # fmt: skip
H.append(sous_titre("2.3 Les solutions existantes et leurs limites"))
H.append(tableau([
    ["Solution", "Limite pour notre besoin"],
    ["Portails officiels (Banque mondiale, BCE, OCDE)", "Un portail par institution ; comparaison et interprétation à faire soi-même"],
    ["Tableur (Excel)", "Collecte et mises à jour manuelles, source perdue, erreurs de copie"],
    ["Terminaux financiers professionnels", "Abonnements coûteux, réservés aux grandes institutions"],
    ["Assistants d'IA généralistes", "Rapides, mais chiffres parfois inventés et sources invérifiables"],
], [6.2 * cm, 10.4 * cm]))  # fmt: skip
H.append(Spacer(1, 10))
H.append(encadre(
    "<b>Question business.</b> Comment permettre à un utilisateur, expert ou non, d'obtenir en quelques minutes une "
    "analyse macroéconomique <b>juste, sourcée et compréhensible</b> à partir de données officielles gratuites, sans "
    "jamais lui présenter un chiffre qu'il ne pourrait pas vérifier ?", fond=colors.HexColor("#FFF6DD"), barre=OR))

# ----------------------------------------------------------------------------- 3. solution
H += [PageBreak()] + section(3, "La solution : MacroLens")
H.append(p(
    "MacroLens est une application web en libre accès, organisée en trois espaces de travail et un assistant présent "
    "sur chaque page. Les captures proviennent de la version en ligne de l'application (décembre 2026)."))
H.append(cartes([
    ("Overview", "Le tableau de bord d'un pays : indicateurs clés de la dernière année, variation sur un an, "
                 "tendances par thème (prix, emploi, production, commerce)."),
    ("Explore", "Plusieurs variables et pays, un graphique par variable, fréquence annuelle, trimestrielle ou "
                "mensuelle, zoom sur 10, 20 ou 50 ans, sources et exports."),
    ("Data Foundry", "Composer un jeu de données (jusqu'à 12 variables), contrôler sa faisabilité règle par règle, "
                     "puis l'exporter en CSV ou Parquet ; chaque ligne garde sa source."),
    ("Ask", "Poser une question en langage naturel et obtenir une réponse dont chaque chiffre est vérifié et "
            "sourcé ; l'assistant peut aussi modifier l'affichage, avec possibilité d'annuler."),
]))  # fmt: skip
H.append(Spacer(1, 12))
H.append(capture("live-overview.png", "Figure 1 : Overview, tableau de bord de la France, avec le panneau de "
                                      "l'assistant Ask à droite."))  # fmt: skip
H.append(capture("live-explore.png", "Figure 2 : Explore, croissance du PIB et inflation de la France depuis 1976, "
                                     "avec la source affichée sous chaque graphique."))  # fmt: skip
H.append(capture("live-foundry.png", "Figure 3 : Data Foundry, fabrication d'un jeu de données en trois étapes "
                                     "(recette, contrôle, fabrication)."))  # fmt: skip
H += [CondPageBreak(7.5 * cm), sous_titre("3.1 Les données couvertes")]
H.append(tableau([
    ["Source", "Contenu", "Couverture"],
    ["<b>Banque mondiale</b>", "Croissance du PIB, inflation, chômage, PIB par habitant, population, exportations "
     "en % du PIB", "217 pays et économies, souvent depuis 1960"],
    ["<b>BCE</b>", "Inflation harmonisée mensuelle (HICP)", "27 pays de l'Union européenne"],
    ["<b>OCDE</b>", "Chômage et inflation mensuels, taux à 10 ans, production industrielle, ventes au détail, "
     "confiance des ménages et des entreprises, PIB trimestriel", "38 à 47 pays selon la série"],
], [3.3 * cm, 8.6 * cm, 4.7 * cm]))  # fmt: skip
H.append(Spacer(1, 6))
H.append(p(
    "Chaque série est conservée sous forme d'<b>instantané</b> : données brutes, requête, empreinte numérique, date de "
    "récupération et attribution. L'application démarre sur ces instantanés vérifiés puis tente de les rafraîchir "
    "auprès des fournisseurs ; si un fournisseur ne répond pas, le graphique l'indique (« Snapshot fallback »)."))

# ----------------------------------------------------------------------------- 4. réponse au problème
H += [CondPageBreak(9 * cm)] + section(4, "Réponse au problème")
H.append(tableau([
    ["Difficulté", "Réponse de MacroLens", "Preuve"],
    ["Dispersion", "Banque mondiale, BCE et OCDE dans un seul espace ; recherche d'un pays par nom ou code ISO",
     "217 pays, trois institutions, un écran"],
    ["Hétérogénéité", "Un graphique par variable avec ses unités ; choix de fréquence ; comparaisons sur les "
     "périodes communes", "Règles codées et testées"],
    ["Données manquantes", "Les années manquantes restent des trous visibles : aucune interpolation",
     "Appliqué aussi dans Data Foundry"],
    ["Traçabilité", "Définition, source, période et date de récupération pour chaque série ; exports avec attribution",
     "Instantanés avec empreinte et manifeste"],
    ["Interprétation", "Ask résume, interprète un graphique, compare des pays et évalue une économie",
     "Réponse en quelques secondes"],
    ["Confiance dans l'IA", "Chiffres calculés par le serveur, comparaisons contrôlées, résultat partiel étiqueté en "
     "cas de panne", "<b>0 chiffre erroné ; 33 / 36 cas réussis</b>"],
], [3.1 * cm, 8.6 * cm, 4.9 * cm]))  # fmt: skip
H.append(sous_titre("4.1 Le cœur de la valeur : un assistant qui n'invente pas"))
H.append(p(
    "MacroLens sépare <b>le calcul</b> de <b>la rédaction</b>. Le modèle de langage ne calcule rien : il choisit des "
    "outils enregistrés en lecture seule (résumer une série, comparer des pays, interpréter un graphique). Le serveur "
    "exécute ces outils sur les données officielles et produit des faits chiffrés avec leur source. Le modèle rédige "
    "ensuite l'explication, et un garde-fou vérifie avant l'affichage que chaque nombre et chaque comparaison "
    "(« au-dessus sur toute la période », « en hausse chaque année ») correspondent aux faits calculés."))
H.append(KeepTogether([schema_assistant(), p("Figure 4 : parcours d'une question dans l'assistant Ask.",
                                             "legende")]))  # fmt: skip
H.append(p(
    "L'assistant connaît aussi l'état de l'écran (pays, période, graphique sélectionné) : « interprète ce graphique » "
    "ou « et pour l'Allemagne ? » sont compris sans précision supplémentaire. Les quasi-égalités (moins de 0,2 point) "
    "sont décrites comme « à peu près identiques », jamais comme un écart."))

# ----------------------------------------------------------------------------- 5. architecture
H += [Spacer(1, 10), CondPageBreak(16 * cm)] + section(5, "Architecture technique")
H.append(p(
    "L'application est un service web unique : l'interface et l'API sont servies ensemble, ce qui évite toute "
    "configuration réseau entre les deux. Les clés d'accès au modèle de langage ne quittent jamais le serveur."))
H.append(KeepTogether([schema_architecture(), p("Figure 5 : architecture de MacroLens (état du code en décembre "
                                                "2026).", "legende")]))  # fmt: skip
H.append(tableau([
    ["Couche", "Technologies"],
    ["Données et calculs", "Python ; instantanés JSON / CSV avec manifeste et empreintes"],
    ["API et assistant", "FastAPI ; modèle de langage via OpenRouter ; outils en lecture seule ; vérification des "
     "affirmations"],
    ["Interface", "React, TypeScript, Vite, TradingView Lightweight Charts, Vega"],
    ["Qualité et déploiement", "Pytest, Vitest, Playwright, GitHub Actions ; Docker et Render"],
], [4.3 * cm, 12.3 * cm]))  # fmt: skip

# ----------------------------------------------------------------------------- 6. fiabilité
H += [Spacer(1, 12), CondPageBreak(9 * cm)] + section(6, "Fiabilité et évaluation")
H.append(chiffres_cles([("366", "tests automatiques côté serveur"), ("102", "tests côté interface"),
                        ("94 / 100", "score de santé après contrôle qualité (72 avant)")]))  # fmt: skip
H.append(Spacer(1, 10))
H.append(p(
    "Lors du contrôle qualité du 19 novembre 2026, tous les tests passaient, en plus de parcours testés dans un vrai "
    "navigateur. Les cinq défauts relevés ont été corrigés. Une modification n'est mise en production que si tous les "
    "contrôles automatiques passent ; sinon, la version précédente reste en ligne."))
H.append(sous_titre("6.1 Évaluation de l'assistant"))
H.append(p(
    "Une suite de 12 cas exécutés trois fois (36 réponses) couvre l'analyse, le pilotage de l'application et des "
    "« pièges » de comparaison. Le seuil d'acceptation exige au moins 90 % de réussite, aucun chiffre ni aucune "
    "comparaison faux, et une note manuelle d'au moins B+."))
H.append(KeepTogether([graphique_modeles(), p("Figure 6 : réussite des trois modèles de langage testés "
                                              "(source : docs/evidence/race-v2-2026-11-15.md).", "legende")]))  # fmt: skip
H.append(tableau([
    ["Modèle testé", "Réussite", "Chiffres faux", "Temps médian", "Coût par réponse"],
    ["<b>Claude Sonnet 5.5</b> (production)", "<b>33 / 36 (91,7 %)</b>", "0", "≈ 12 s", "≈ 0,024 $"],
    ["Nemotron 3 Ultra (développement)", "32 / 36 après corrections", "0", "4,2 s", "≈ 0,0045 $"],
    ["gpt-oss-120b (écarté)", "27 / 36 (75 %)", "0", "6,6 s", "≈ 0,0007 $"],
], [5.0 * cm, 4.1 * cm, 2.3 * cm, 2.5 * cm, 2.7 * cm]))  # fmt: skip
H.append(Spacer(1, 8))
H.append(encadre(
    "<b>Choix du modèle.</b> La production utilise le modèle le plus fiable, car une erreur visible coûte plus cher "
    "que quelques centimes par réponse. Le développement utilise un modèle cinq fois moins cher et trois fois plus "
    "rapide, suffisant pour tester les évolutions."))

# ----------------------------------------------------------------------------- 7. valeur, limites, conclusion
H += [Spacer(1, 12), CondPageBreak(9 * cm)] + section(7, "Valeur créée, limites et perspectives")
H.append(tableau([
    ["", "Sans MacroLens", "Avec MacroLens"],
    ["<b>Comparer 3 indicateurs sur 5 pays</b>", "Collecte et mise en forme manuelles", "Quelques clics, graphique et CSV prêts"],
    ["<b>Fiabilité des chiffres</b>", "Dépend de la saisie ; IA invérifiable", "Faits calculés par le serveur, 0 erreur mesurée"],
    ["<b>Traçabilité</b>", "Source souvent perdue", "Source, date et définition conservées"],
    ["<b>Coût</b>", "Temps d'analyste ou abonnement", "Données gratuites ; ≈ 0,025 $ par question"],
], [4.6 * cm, 6.0 * cm, 6.0 * cm]))  # fmt: skip
H.append(Spacer(1, 9))
H.append(encadre(
    "<b>Exemple d'usage.</b> Une équipe risque de crédit doit justifier, pour ses provisions IFRS 9, l'évolution de la "
    "croissance, du chômage et des taux en France et chez ses partenaires. Elle compare les séries dans Explore, "
    "demande à Ask un résumé chiffré et sourcé, puis exporte le jeu de données depuis Data Foundry : la note est "
    "produite plus vite et chaque chiffre reste vérifiable."))
H.append(sous_titre("7.1 Limites"))
H += puces([
    "<b>Causes</b> : les indicateurs décrivent ce qui s'est passé sans établir pourquoi.",
    "<b>Couverture</b> : les séries mensuelles et trimestrielles ne couvrent qu'une quarantaine de pays.",
    "<b>Hébergement gratuit</b> : le service se met en veille après 15 minutes d'inactivité ; le réveil prend environ "
    "une minute.",
    "<b>Évaluation</b> : une suite de tests réussie ne garantit pas une interprétation utile ; une relecture humaine "
    "reste nécessaire.",
])
H.append(sous_titre("7.2 Perspectives"))
H += puces([
    "Expliquer le « pourquoi » par les données : composantes du PIB, dette, compte courant.",
    "Intégrer des prévisions officielles (FMI, OCDE, Commission européenne), clairement distinguées des observations.",
    "Situer un pays parmi les 217 et identifier ses pays comparables par regroupement statistique.",
])
H += [Spacer(1, 4), CondPageBreak(5 * cm)] + section(8, "Conclusion")
H.append(p(
    "MacroLens rend les données macroéconomiques officielles <b>rapides à exploiter</b> sans sacrifier la "
    "<b>rigueur</b>. L'application réunit des sources dispersées, respecte leurs unités et leurs lacunes, conserve "
    "leur provenance et ajoute une analyse en langage naturel. Son choix central, faire calculer les chiffres par le "
    "serveur et réserver la rédaction au modèle de langage, lève le principal frein à l'usage professionnel de l'IA : "
    "le chiffre inventé. Les évaluations le confirment : aucun chiffre erroné et 91,7 % de cas réussis, pour environ "
    "0,025 $ par réponse."))

H.append(Spacer(1, 6))
H.append(sous_titre("Ce qu'il faut retenir"))
H.append(cartes([
    ("Un vrai problème", "Les données officielles sont gratuites, mais lentes à exploiter et faciles à mal "
                         "interpréter ; l'IA généraliste n'est pas fiable."),
    ("Une réponse fiable", "Trois sources réunies, des règles statistiques codées, et un assistant qui rédige sans "
                           "jamais calculer : le serveur vérifie chaque chiffre."),
    ("Une valeur mesurée", "217 pays, 0 chiffre erroné, 91,7 % de cas réussis, environ 0,025 $ par réponse, 468 "
                           "tests automatiques."),
], colonnes=3))  # fmt: skip
H.append(Spacer(1, 22))
_fin = ParagraphStyle("fin", fontName="Corps", fontSize=10, leading=15, textColor=colors.HexColor("#C9DDEC"))
_fin_titre = ParagraphStyle("fin_titre", fontName="Titre-Gras", fontSize=17, leading=22, textColor=BLANC)
_bloc = Table([[Image(str(LOGO), width=2.3 * cm, height=2.3 * cm), [
    Paragraph("MacroLens", _fin_titre), Spacer(1, 3),
    Paragraph(f"<b>{AUTEURS[0]}</b>  ·  <b>{AUTEURS[1]}</b>", ParagraphStyle("fa", parent=_fin, textColor=OR)),
    Paragraph(f"{FORMATION}<br/>{UNIVERSITE}", _fin),
    Paragraph(f"Application : {APP_URL}<br/>Code source : {DEPOT_URL}", _fin)]]],
    colWidths=[3.2 * cm, LARGEUR - 3.2 * cm])  # fmt: skip
_bloc.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NUIT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LEFTPADDING", (0, 0), (0, 0), 16), ("TOPPADDING", (0, 0), (-1, -1), 16),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 16), ("LINEABOVE", (0, 0), (-1, 0), 3, OR)]))  # fmt: skip
H.append(_bloc)

doc = Rapport(SORTIE)
doc.multiBuild(H)
print(f"Rapport généré : {SORTIE}")
