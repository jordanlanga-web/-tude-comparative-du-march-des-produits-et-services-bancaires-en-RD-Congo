"""
Configuration du pipeline de nettoyage - Produits & services bancaires RDC.

Modifie ces valeurs et relance `python src/build_dataset.py` pour tout
recalculer.
"""

from pathlib import Path

# --- Chemins ---------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent
SOURCE_XLSX = ROOT_DIR / "Produits _et_services bancaires RDC _vf.xlsx"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
FLAGS_DIR = ROOT_DIR / "data" / "flags"

# --- Hypothèses de change ---------------------------------------------------
# Taux utilisé UNIQUEMENT pour permettre un classement inter-devises
# (ex. comparer un compte coté en CDF pur à un compte coté en USD).
# Toutes les tables conservent aussi le montant natif + la devise détectée,
# donc ce taux peut être changé sans perte d'information.
USD_TO_CDF = 2300.0
EUR_TO_USD = 1.08  # approximatif, utilisé seulement si des montants EUR doivent être comparés

# --- Segments clients reconnus ---------------------------------------------
SEGMENTS = ["Particulier", "PME/Société", "Etablissement", "ONG"]
