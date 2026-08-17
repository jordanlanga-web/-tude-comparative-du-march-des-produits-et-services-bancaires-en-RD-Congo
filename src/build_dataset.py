"""
Orchestrateur du pipeline de nettoyage.

Usage :
    python src/build_dataset.py

Lit le classeur source (config.SOURCE_XLSX), nettoie chaque feuille utile
(feuille "AUTRES" exclue pour l'instant - collage brut non structuré),
exporte :
  - data/processed/<theme>.csv           un CSV propre par thématique
  - data/processed/produits_consolides.csv   un CSV long, une ligne = un
    produit bancaire comparable (banque, catégorie, segment, montants,
    taux, devise natif + équivalent USD au taux de config.USD_TO_CDF)
  - data/flags/a_verifier.csv            tous les cas ambigus détectés
    pendant le parsing (devise incertaine, taux suspect, alias de banque
    non reconnu, segment atypique...) - à relire avant de faire confiance
    aux classements du dashboard sur ces lignes précises.

Relancer ce script après toute modification du fichier source ou de
config.py (ex. changement du taux USD/CDF) régénère tout.
"""

import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

import clean_sheets as cs
from parsing import normalize_text
import config as cfg


def _to_usd(montant, devise):
    if montant is None or pd.isna(montant):
        return None
    if devise == "USD" or devise is None:
        return montant
    if devise == "CDF":
        return montant / cfg.USD_TO_CDF
    if devise == "EUR":
        return montant * cfg.EUR_TO_USD
    return None  # devise non gérée (GBP, CFA...) : pas de conversion auto


def build_all():
    cfg.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    cfg.FLAGS_DIR.mkdir(parents=True, exist_ok=True)

    xls = pd.ExcelFile(cfg.SOURCE_XLSX)

    print("Nettoyage des feuilles...")
    comptes = cs.clean_comptes(xls)
    cartes = cs.clean_cartes(xls)
    portefeuille = cs.clean_portefeuille(xls)
    assurances = cs.clean_assurances(xls)
    cheques = cs.clean_cheques(xls)
    placement = cs.clean_placement(xls)
    transferts = cs.clean_transferts(xls)
    atms = cs.clean_atms(xls)
    packs = cs.clean_packs(xls)
    credits_pp = cs.clean_credits_pp(xls)
    credits_pm = cs.clean_credits_pm(xls)
    services_nb, rse = cs.clean_services_non_bancaire(xls)

    exports = {
        "comptes_bancaires.csv": comptes,
        "cartes_bancaires.csv": cartes,
        "portefeuille_electronique.csv": portefeuille,
        "assurances.csv": assurances,
        "cheques_op.csv": cheques,
        "placement.csv": placement,
        "transferts_argent.csv": transferts,
        "atms.csv": atms,
        "packs.csv": packs,
        "credits_particuliers.csv": credits_pp,
        "credits_entreprises.csv": credits_pm,
        "services_non_bancaire.csv": services_nb,
        "rse_fondation.csv": rse,
    }

    print("Export des CSV par thématique...")
    for filename, df in exports.items():
        path = cfg.PROCESSED_DIR / filename
        df.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"  {filename:35s} {df.shape[0]:4d} lignes -> {path}")

    # -----------------------------------------------------------------
    # Table consolidée : une ligne = un produit bancaire comparable
    # -----------------------------------------------------------------
    print("\nConstruction de la table consolidée...")
    rows = []

    for _, r in comptes.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Compte bancaire", sous_type=r["type_produit"],
            segment_client=r["segment_client"],
            montant_min=r["depot_min_montant"], montant_max=r["depot_min_montant"],
            montant_devise=r["depot_min_devise"], montant_role="depot_minimum",
            taux_min=r["taux_interet_min"], taux_max=r["taux_interet_max"],
            frais_recurrent_montant=r["frais_tenue_montant"], frais_recurrent_devise=r["frais_tenue_devise"],
            ambigu=bool(r["depot_min_devise_ambigue"]) or bool(r["segment_ambigu"]),
            source_feuille=r["source_feuille"], source_ligne=r["source_ligne"],
        ))

    for _, r in cartes.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Carte bancaire", sous_type=r["nom_carte"],
            segment_client=None,
            montant_min=r["prix_montant"], montant_max=r["prix_montant"],
            montant_devise=r["prix_devise"], montant_role="prix_carte",
            taux_min=None, taux_max=None,
            frais_recurrent_montant=r["frais_atm_montant_fixe"], frais_recurrent_devise=r["frais_atm_devise_fixe"],
            ambigu=bool(r["prix_devise_ambigue"]),
            source_feuille=r["source_feuille"], source_ligne=r["source_ligne"],
        ))

    for _, r in credits_pp.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Crédit particulier", sous_type=r["credit_type"],
            segment_client="Particulier",
            montant_min=r["montant_min"], montant_max=r["montant_max"],
            montant_devise=r["montant_devise"], montant_role="plafond_credit",
            taux_min=r["taux_min"], taux_max=r["taux_max"],
            frais_recurrent_montant=None, frais_recurrent_devise=None,
            ambigu=bool(r["taux_suspect"]),
            source_feuille=r["source_feuille"], source_ligne=None,
        ))

    for _, r in credits_pm.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Crédit entreprise", sous_type=r["credit_type"],
            segment_client="PME/Société",
            montant_min=r["montant_min"], montant_max=r["montant_max"],
            montant_devise=r["montant_devise"], montant_role="plafond_credit",
            taux_min=r["taux_min"], taux_max=r["taux_max"],
            frais_recurrent_montant=None, frais_recurrent_devise=None,
            ambigu=bool(r["taux_suspect"]) or (r["taxonomie"] == "banque_propre"),
            source_feuille=r["source_feuille"], source_ligne=None,
        ))

    for _, r in placement.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Placement", sous_type=r["type_produit"],
            segment_client=None,
            montant_min=r["depot_min_montant"], montant_max=r["depot_min_montant"],
            montant_devise=r["depot_min_devise"], montant_role="depot_minimum",
            taux_min=r["taux_min"], taux_max=r["taux_max"],
            frais_recurrent_montant=None, frais_recurrent_devise=None,
            ambigu=False,
            source_feuille=r["source_feuille"], source_ligne=r["source_ligne"],
        ))

    for _, r in packs.iterrows():
        rows.append(dict(
            banque=r["banque"], categorie="Pack", sous_type=r["nom_pack"],
            segment_client="Particulier",
            montant_min=r["cout_mensuel_montant"], montant_max=r["cout_mensuel_montant"],
            montant_devise=r["cout_mensuel_devise"], montant_role="cout_mensuel",
            taux_min=None, taux_max=None,
            frais_recurrent_montant=None, frais_recurrent_devise=None,
            ambigu=False,
            source_feuille=r["source_feuille"], source_ligne=None,
        ))

    consolide = pd.DataFrame(rows)
    consolide["montant_min_usd"] = consolide.apply(
        lambda r: _to_usd(r["montant_min"], r["montant_devise"]), axis=1)
    consolide["montant_max_usd"] = consolide.apply(
        lambda r: _to_usd(r["montant_max"], r["montant_devise"]), axis=1)
    consolide["taux_change_usd_cdf_utilise"] = cfg.USD_TO_CDF

    path = cfg.PROCESSED_DIR / "produits_consolides.csv"
    consolide.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  produits_consolides.csv{'':12s} {consolide.shape[0]:4d} lignes -> {path}")

    # -----------------------------------------------------------------
    # Rapport des cas ambigus à vérifier manuellement
    # -----------------------------------------------------------------
    print("\nConstruction du rapport de flags...")
    flags = []

    def _add_flags(df, source_name, checks):
        # checks: {colonne_booleenne: (raison, colonne_detail)}
        for col, (reason, detail_col) in checks.items():
            if col not in df.columns:
                continue
            mask = df[col].fillna(False).astype(bool)
            for _, r in df[mask].iterrows():
                flags.append(dict(
                    source_feuille=source_name, banque=r.get("banque"),
                    raison=reason,
                    detail=r.get(detail_col) if detail_col else None,
                ))

    _add_flags(comptes, "COMPTES BANCAIRES", {
        "depot_min_devise_ambigue": (
            "Devise du dépôt minimum incertaine (texte vs colonne Devise)", "depot_min_raw"),
        "segment_ambigu": (
            "Segment client atypique (ex: compte 'Entreprise' pour une personne physique)",
            "type_compte_raw"),
    })
    _add_flags(cartes, "CARTES BANCAIRES", {
        "prix_devise_ambigue": ("Devise du prix de la carte incertaine", "prix_raw"),
    })
    _add_flags(credits_pp, "CREDITS P. P", {
        "taux_suspect": (
            "Le texte du taux évoque une couverture/valeur, pas forcément un taux d'intérêt",
            "taux_raw"),
    })
    _add_flags(credits_pm, "CREDITS P.M", {
        "taux_suspect": (
            "Le texte du taux évoque une couverture/valeur, pas forcément un taux d'intérêt",
            "taux_raw"),
    })

    unrecognized = []
    for name, df in exports.items():
        if "banque_alias_reconnu" in df.columns:
            bad = df[~df["banque_alias_reconnu"]]
            for _, r in bad.iterrows():
                unrecognized.append(dict(
                    source_feuille=name, banque=r.get("banque"),
                    raison="Nom de banque non reconnu par la table d'alias (vérifier canonical_bank)",
                    detail=r.get("banque_brut"),
                ))

    flags_df = pd.DataFrame(flags + unrecognized)
    flags_path = cfg.FLAGS_DIR / "a_verifier.csv"
    flags_df.to_csv(flags_path, index=False, encoding="utf-8-sig")
    print(f"  a_verifier.csv{'':22s} {flags_df.shape[0]:4d} lignes -> {flags_path}")

    print("\nTerminé.")
    return exports, consolide, flags_df


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    build_all()
