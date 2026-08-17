"""Génère les graphiques Plotly autonomes (PNG) utilisés dans le rapport PDF
et la présentation PowerPoint. Lire depuis data/processed/, exporter dans
deliverables/charts/ via kaleido."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import config as cfg

OUT = Path(__file__).resolve().parent / "charts"
OUT.mkdir(exist_ok=True)

PALETTE = px.colors.qualitative.Set2
TEMPLATE = "plotly_white"
W, H = 1100, 620


def to_usd(m, d):
    if pd.isna(m):
        return None
    if d == "CDF":
        return m / cfg.USD_TO_CDF
    if d in (None, "USD"):
        return m
    return None


def save(fig, name, w=W, h=H):
    fig.update_layout(template=TEMPLATE, font=dict(size=14), margin=dict(t=70, b=60, l=60, r=30))
    fig.write_image(str(OUT / name), width=w, height=h, scale=2)
    print("chart:", name)


comptes = pd.read_csv(cfg.PROCESSED_DIR / "comptes_bancaires.csv")
cartes = pd.read_csv(cfg.PROCESSED_DIR / "cartes_bancaires.csv")
pp = pd.read_csv(cfg.PROCESSED_DIR / "credits_particuliers.csv")
pm = pd.read_csv(cfg.PROCESSED_DIR / "credits_entreprises.csv")
placement = pd.read_csv(cfg.PROCESSED_DIR / "placement.csv")
portefeuille = pd.read_csv(cfg.PROCESSED_DIR / "portefeuille_electronique.csv")
atms = pd.read_csv(cfg.PROCESSED_DIR / "atms.csv")
consolide = pd.read_csv(cfg.PROCESSED_DIR / "produits_consolides.csv")

# 1. Coût 1ère année - compte courant particulier (meilleure offre par banque)
cc = comptes[(comptes.segment_client == "Particulier") & (comptes.type_produit == "Compte courant")].copy()
cc["depot_usd"] = cc.apply(lambda r: to_usd(r.depot_min_montant, r.depot_min_devise), axis=1)
cc["frais_usd"] = cc.apply(lambda r: to_usd(r.frais_tenue_montant, r.frais_tenue_devise), axis=1)
cc["cout1"] = cc["depot_usd"].fillna(0) + cc["frais_usd"].fillna(0) * 12
best_cc = cc.dropna(subset=["cout1"]).sort_values("cout1").drop_duplicates("banque")
fig = px.bar(
    best_cc, x="banque", y="cout1", color="banque", color_discrete_sequence=PALETTE,
    labels={"cout1": "Coût estimé 1ère année (USD)", "banque": ""},
    title="Compte courant particulier — coût 1ère année (dépôt min. + 12 mois de frais)",
)
fig.update_layout(showlegend=False, xaxis_tickangle=-35)
save(fig, "01_comptes_cout_annee1.png")

# 2. Cartes débit internationales les moins chères
cf = cartes[(cartes.origine == "Internationale") & (cartes.type_carte == "Débit")].copy()
cf["prix_usd"] = cf.apply(lambda r: to_usd(r.prix_montant, r.prix_devise), axis=1)
top_cartes = cf.dropna(subset=["prix_usd"]).sort_values("prix_usd").head(10)
fig = px.bar(
    top_cartes, x="nom_carte", y="prix_usd", color="banque", color_discrete_sequence=PALETTE,
    labels={"prix_usd": "Prix (USD)", "nom_carte": ""},
    title="Cartes de débit internationales les moins chères à l'achat",
)
fig.update_layout(xaxis_tickangle=-35)
save(fig, "02_cartes_debit_moins_cheres.png")

# 3. Taux moyen par type de crédit particulier
agg = (
    pp.dropna(subset=["taux_min", "taux_max"])
    .groupby("credit_type")
    .agg(taux_min_moyen=("taux_min", "mean"), taux_max_moyen=("taux_max", "mean"))
    .reset_index()
    .sort_values("taux_min_moyen")
)
fig = go.Figure()
fig.add_trace(go.Bar(name="Taux min moyen", x=agg["credit_type"], y=agg["taux_min_moyen"], marker_color=PALETTE[0]))
fig.add_trace(go.Bar(name="Taux max moyen", x=agg["credit_type"], y=agg["taux_max_moyen"], marker_color=PALETTE[1]))
fig.update_layout(barmode="group", xaxis_tickangle=-35, yaxis_title="Taux d'intérêt moyen (%)",
                   title="Crédits particuliers — taux moyen par type (périodicités mêlées, voir rapport)")
save(fig, "03_credits_pp_taux_par_type.png", h=680)

# 4. Prêt personnel - comparatif annualisé
pret = pp[pp.credit_type.str.contains("Prêt Personnel", na=False)].dropna(subset=["taux_min"]).copy()
pret["taux_min_an"] = pret.apply(lambda r: r.taux_min * 12 if r.taux_periode == "mois" else r.taux_min, axis=1)
pret["taux_max_an"] = pret.apply(lambda r: r.taux_max * 12 if r.taux_periode == "mois" else r.taux_max, axis=1)
pret = pret.sort_values("taux_min_an")
fig = go.Figure()
fig.add_trace(go.Bar(name="Taux min (annualisé)", x=pret["banque"], y=pret["taux_min_an"], marker_color=PALETTE[2]))
fig.add_trace(go.Bar(name="Taux max (annualisé)", x=pret["banque"], y=pret["taux_max_an"], marker_color=PALETTE[3]))
fig.update_layout(barmode="group", xaxis_tickangle=-35, yaxis_title="Taux annualisé (%)",
                   title="Prêt personnel non affecté — comparatif annualisé (taux mensuels x12)")
save(fig, "04_pret_personnel_annualise.png")

# 5. Meilleur rendement DAT en USD
pf = placement[placement.taux_devise == "USD"].dropna(subset=["taux_max"]).sort_values("taux_max", ascending=False)
fig = px.bar(
    pf, x="banque", y="taux_max", color="banque", color_discrete_sequence=PALETTE,
    labels={"taux_max": "Taux max annoncé (%)", "banque": ""},
    title="Dépôt à terme en USD — meilleur rendement annoncé par banque",
)
fig.update_layout(showlegend=False, xaxis_tickangle=-35)
save(fig, "05_placement_dat_usd.png")

# 6. Score digital
dig = portefeuille.sort_values("nb_canaux_digitaux", ascending=False)
fig = px.bar(
    dig, x="banque", y="nb_canaux_digitaux", color="banque", color_discrete_sequence=PALETTE,
    labels={"nb_canaux_digitaux": "Canaux digitaux disponibles (sur 6)", "banque": ""},
    title="Complétude de l'offre digitale par banque",
)
fig.update_layout(showlegend=False, xaxis_tickangle=-35)
save(fig, "06_score_digital.png")

# 7. Densité DAB par province
prov = atms.groupby("province").size().reset_index(name="nb_dab").sort_values("nb_dab", ascending=False)
fig = px.bar(
    prov, x="province", y="nb_dab", color="nb_dab", color_continuous_scale="Teal",
    labels={"nb_dab": "Nombre de DAB recensés", "province": ""},
    title="Densité de DAB par province",
)
fig.update_layout(xaxis_tickangle=-40, coloraxis_showscale=False)
save(fig, "07_densite_dab_province.png", h=680)

# 8. Complétude tous produits confondus
comp = consolide.groupby("banque")["categorie"].nunique().reset_index(name="nb_cat").sort_values("nb_cat", ascending=False)
fig = px.bar(
    comp, x="banque", y="nb_cat", color="banque", color_discrete_sequence=PALETTE,
    labels={"nb_cat": "Catégories de produits couvertes (sur 6)", "banque": ""},
    title="Banques les plus complètes — tous produits confondus",
)
fig.update_layout(showlegend=False, xaxis_tickangle=-35)
save(fig, "08_completude_banques.png")

print("Terminé -", len(list(OUT.glob("*.png"))), "graphiques générés.")
