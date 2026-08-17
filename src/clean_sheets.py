"""
Nettoyage feuille par feuille du classeur "Produits et services bancaires RDC".

Chaque fonction clean_xxx(xls) prend un pandas.ExcelFile déjà ouvert et
retourne un (ou plusieurs) DataFrame(s) propre(s), avec :
  - noms de banques canonicalisés (voir parsing.canonical_bank)
  - montants/taux parsés en colonnes numériques + colonnes _raw conservées
  - une colonne 'source_feuille' et 'source_ligne' pour tracer l'origine

Rien n'est deviné silencieusement : les cas ambigus (devise incertaine,
montant non parsable, alias de banque non reconnu) sont marqués par des
colonnes booléennes *_ambigu, collectées ensuite dans un rapport de flags.
"""

import re
import pandas as pd
import numpy as np

from parsing import (
    normalize_text, canonical_bank, parse_montant, parse_taux,
    parse_frais_mixte, detect_currencies,
)


def _clean_bank_col(series):
    names, matched = [], []
    for v in series:
        n, m = canonical_bank(v)
        names.append(n)
        matched.append(m)
    return pd.Series(names, index=series.index), pd.Series(matched, index=series.index)


def _strip_cols(df):
    df.columns = [normalize_text(c) for c in df.columns]
    return df


def _normalize_place_name(v):
    """Unifie les graphies de province/ville : 'Kongo Central' == 'Kongo central',
    'Kwango ' == 'Kwango', 'Haut -Katanga' -> 'Haut-Katanga'."""
    if pd.isna(v):
        return v
    t = normalize_text(v)
    t = re.sub(r"\s*-\s*", "-", t)
    return t.title()


# ===========================================================================
# COMPTES BANCAIRES
# ===========================================================================

def _infer_segment_compte(personne, type_compte):
    p = normalize_text(personne).lower()
    tc = normalize_text(type_compte)
    tc_low = tc.lower()
    if "morale" in p:
        if "ong" in tc_low:
            return "ONG", False
        if "societe" in tc_low or "société" in tc_low:
            return "PME/Société", False
        if "etablissement" in tc_low or "établissement" in tc_low:
            return "Etablissement", False
        return "PME/Société", True
    # personne physique
    if tc_low.strip() == "entreprise":
        return "Particulier", True  # compte "Entreprise" pour une personne physique: cas atypique
    return "Particulier", False


def _categorize_type_compte(tc, segment):
    if segment != "Particulier":
        return segment  # Société/Etablissement/ONG : le "type" EST le segment, pas un produit
    t = normalize_text(tc).lower()
    if "epargne" in t:
        return "Epargne"
    if "courant" in t or "libanga" in t:
        return "Compte courant"
    return normalize_text(tc)  # produits nommés (Smiley, Academia, Entreprise...)


def clean_comptes(xls):
    df = pd.read_excel(xls, sheet_name="COMPTES BANCAIRES ", header=0)
    df = _strip_cols(df)
    df = df.rename(columns={
        "Banques": "banque_brut",
        "Dépôt minimum": "depot_min_raw",
        "Type de compte": "type_compte_raw",
        "Personne": "personne_raw",
        "Frais de tenue de compte": "frais_tenue_raw",
        "Taux d'intérêt": "taux_interet_raw",
        "Cout de relevé ou de l’extrait bancaire": "frais_releve_raw",
        "Devise": "devise_raw",
    })
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)

    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])

    segs, seg_flags = [], []
    for p, tc in zip(df["personne_raw"], df["type_compte_raw"]):
        s, f = _infer_segment_compte(p, tc)
        segs.append(s)
        seg_flags.append(f)
    df["segment_client"] = segs
    df["segment_ambigu"] = seg_flags

    df["type_produit"] = [
        _categorize_type_compte(tc, seg)
        for tc, seg in zip(df["type_compte_raw"], df["segment_client"])
    ]

    dep = df.apply(lambda r: parse_montant(r["depot_min_raw"], r["devise_raw"]), axis=1)
    df["depot_min_montant"] = dep.apply(lambda d: d["montant_min"])
    df["depot_min_devise"] = dep.apply(lambda d: d["devise"])
    df["depot_min_statut"] = dep.apply(lambda d: d["statut"])
    df["depot_min_devise_ambigue"] = dep.apply(lambda d: d["devise_ambigue"])

    frais = df.apply(lambda r: parse_montant(r["frais_tenue_raw"], r["devise_raw"]), axis=1)
    df["frais_tenue_montant"] = frais.apply(lambda d: d["montant_min"])
    df["frais_tenue_devise"] = frais.apply(lambda d: d["devise"])
    df["frais_tenue_statut"] = frais.apply(lambda d: d["statut"])

    taux = df["taux_interet_raw"].apply(parse_taux)
    df["taux_interet_min"] = taux.apply(lambda d: d["taux_min"])
    df["taux_interet_max"] = taux.apply(lambda d: d["taux_max"])
    df["taux_interet_multi_devise"] = taux.apply(lambda d: d["multi_devise"])

    df["source_feuille"] = "COMPTES BANCAIRES"
    df["source_ligne"] = df.index + 2  # +2 = ligne Excel réelle (1 header + 1-index)

    cols = [
        "source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
        "segment_client", "segment_ambigu", "type_produit", "type_compte_raw", "personne_raw",
        "depot_min_montant", "depot_min_devise", "depot_min_statut", "depot_min_devise_ambigue", "depot_min_raw",
        "frais_tenue_montant", "frais_tenue_devise", "frais_tenue_statut", "frais_tenue_raw",
        "taux_interet_min", "taux_interet_max", "taux_interet_multi_devise", "taux_interet_raw",
        "frais_releve_raw", "devise_raw",
    ]
    return df[cols]


# ===========================================================================
# CARTES BANCAIRES
# ===========================================================================

def clean_cartes(xls):
    df = pd.read_excel(xls, sheet_name="CARTES BANCAIRES", header=0)
    df = _strip_cols(df)
    df = df.rename(columns={
        "Banques": "banque_brut",
        "Cartes": "nom_carte",
        "Origine": "origine",
        "Type": "type_carte",
        "Devises": "devise_raw",
        "Prix de la carte": "prix_raw",
        "Frais sur la carte via ATM": "frais_atm_raw",
        "Comptes liés": "compte_lie",
    })
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)
    df = df[df["banque_brut"].astype(str).str.strip() != "x"].reset_index(drop=True)

    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])
    for c in ["nom_carte", "origine", "type_carte", "compte_lie"]:
        df[c] = df[c].apply(lambda v: normalize_text(v) if pd.notna(v) else v)

    prix = df.apply(lambda r: parse_montant(r["prix_raw"], r["devise_raw"]), axis=1)
    df["prix_montant"] = prix.apply(lambda d: d["montant_min"])
    df["prix_devise"] = prix.apply(lambda d: d["devise"])
    df["prix_statut"] = prix.apply(lambda d: d["statut"])
    df["prix_devise_ambigue"] = prix.apply(lambda d: d["devise_ambigue"])

    atm = df["frais_atm_raw"].apply(parse_frais_mixte)
    df["frais_atm_pct_min"] = atm.apply(lambda d: d["taux_min"])
    df["frais_atm_pct_max"] = atm.apply(lambda d: d["taux_max"])
    df["frais_atm_montant_fixe"] = atm.apply(lambda d: d["montant_fixe"])
    df["frais_atm_devise_fixe"] = atm.apply(lambda d: d["devise_fixe"])

    df["source_feuille"] = "CARTES BANCAIRES"
    df["source_ligne"] = df.index + 2

    cols = [
        "source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
        "nom_carte", "origine", "type_carte",
        "prix_montant", "prix_devise", "prix_statut", "prix_devise_ambigue", "prix_raw",
        "frais_atm_pct_min", "frais_atm_pct_max", "frais_atm_montant_fixe", "frais_atm_devise_fixe", "frais_atm_raw",
        "compte_lie", "devise_raw",
    ]
    return df[cols]


# ===========================================================================
# PORTEFEUILLE ELECTRONIQUE (score digital)
# ===========================================================================

def clean_portefeuille(xls):
    df = pd.read_excel(xls, sheet_name="PORTEFEUILLE ELECTRONIQUE ", header=0)
    df.columns = ["banque_brut"] + [normalize_text(c) for c in df.columns[1:]]
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)
    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])

    canal_cols = list(df.columns[1:-2])  # toutes sauf banque_brut/banque/alias
    for c in canal_cols:
        df[c + "_dispo"] = df[c].notna()
    df["nb_canaux_digitaux"] = df[[c + "_dispo" for c in canal_cols]].sum(axis=1)

    df["source_feuille"] = "PORTEFEUILLE ELECTRONIQUE"
    df["source_ligne"] = df.index + 2
    cols = ["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
            "nb_canaux_digitaux"] + canal_cols + [c + "_dispo" for c in canal_cols]
    return df[cols]


# ===========================================================================
# ASSURANCES (qualitatif, pas de prix)
# ===========================================================================

def clean_assurances(xls):
    df = pd.read_excel(xls, sheet_name="ASSURANCES", header=None)
    header_row = 0
    cols = {
        2: "banque_brut", 3: "type_produit", 4: "type_produit_variante",
        5: "couverture", 6: "duree", 7: "conditions", 8: "commentaires",
    }
    df = df.iloc[1:].reset_index(drop=True)  # skip header row
    sub = df[list(cols.keys())].rename(columns=cols)
    sub["banque_brut"] = sub["banque_brut"].ffill()
    sub = sub.dropna(subset=["type_produit"]).reset_index(drop=True)
    sub["banque"], sub["banque_alias_reconnu"] = _clean_bank_col(sub["banque_brut"])
    # fusionne type_produit + variante (souvent la formule précise est en colonne voisine)
    sub["produit"] = sub.apply(
        lambda r: normalize_text(r["type_produit"]) if pd.isna(r["type_produit_variante"])
        else f"{normalize_text(r['type_produit'])} - {normalize_text(r['type_produit_variante'])}",
        axis=1,
    )
    sub["source_feuille"] = "ASSURANCES"
    sub["source_ligne"] = sub.index + 3
    cols_out = ["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
                "produit", "couverture", "duree", "conditions", "commentaires"]
    return sub[cols_out]


# ===========================================================================
# CHEQUES & OP (texte libre, prix parsés au mieux)
# ===========================================================================

def clean_cheques(xls):
    df = pd.read_excel(xls, sheet_name="CHEQUES & OP ", header=None)
    df = df.iloc[3:].reset_index(drop=True)
    df = df[[1, 2, 3]]
    df.columns = ["banque_brut", "cheques_raw", "op_raw"]
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)
    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])

    ch = df["cheques_raw"].apply(lambda x: parse_montant(x))
    df["cheques_prix_montant"] = ch.apply(lambda d: d["montant_min"])
    df["cheques_prix_devise"] = ch.apply(lambda d: d["devise"])

    op = df["op_raw"].apply(lambda x: parse_montant(x))
    df["op_prix_montant"] = op.apply(lambda d: d["montant_min"])
    df["op_prix_devise"] = op.apply(lambda d: d["devise"])

    df["source_feuille"] = "CHEQUES & OP"
    df["source_ligne"] = df.index + 4
    cols = ["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
            "cheques_prix_montant", "cheques_prix_devise", "cheques_raw",
            "op_prix_montant", "op_prix_devise", "op_raw"]
    return df[cols]


# ===========================================================================
# PLACEMENT (dépôt à terme) - vertical ffill sur banque, lignes = tranches devise
# ===========================================================================

def clean_placement(xls):
    df = pd.read_excel(xls, sheet_name="PLACEMENT", header=None)
    df = df.iloc[3:].reset_index(drop=True)
    df = df[[2, 3, 4, 5, 6, 7]]
    df.columns = ["banque_brut", "type_produit", "taux_raw", "depot_min_raw", "duree_raw", "conditions_raw"]
    df["banque_brut"] = df["banque_brut"].ffill()
    df["type_produit"] = df["type_produit"].ffill()
    # "Dépôt à terme (DAT)" et "Dépôt à terme" désignent le même produit -> même libellé
    df["type_produit"] = df["type_produit"].apply(
        lambda v: re.sub(r"\s*\(dat\)\s*$", "", normalize_text(v), flags=re.IGNORECASE) if pd.notna(v) else v
    )
    df["depot_min_raw"] = df.groupby(df["banque_brut"].ne(df["banque_brut"].shift()).cumsum())["depot_min_raw"].ffill()
    df["duree_raw"] = df.groupby(df["banque_brut"].ne(df["banque_brut"].shift()).cumsum())["duree_raw"].ffill()
    df["conditions_raw"] = df.groupby(df["banque_brut"].ne(df["banque_brut"].shift()).cumsum())["conditions_raw"].ffill()
    df = df.dropna(subset=["banque_brut", "taux_raw"], how="any").reset_index(drop=True)

    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])

    # devise de la ligne de taux : détectée dans le texte du taux lui-même
    df["taux_devise"] = df["taux_raw"].apply(lambda t: (detect_currencies(t) or [None])[0])
    taux = df["taux_raw"].apply(parse_taux)
    df["taux_min"] = taux.apply(lambda d: d["taux_min"])
    df["taux_max"] = taux.apply(lambda d: d["taux_max"])

    dep = df.apply(lambda r: parse_montant(r["depot_min_raw"]), axis=1)
    df["depot_min_montant"] = dep.apply(lambda d: d["montant_min"])
    df["depot_min_devise"] = dep.apply(lambda d: d["devise"])
    df["depot_min_statut"] = dep.apply(lambda d: d["statut"])

    df["source_feuille"] = "PLACEMENT"
    df["source_ligne"] = df.index + 4
    cols = ["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
            "type_produit", "taux_devise", "taux_min", "taux_max", "taux_raw",
            "depot_min_montant", "depot_min_devise", "depot_min_statut", "depot_min_raw",
            "duree_raw", "conditions_raw"]
    return df[cols]


# ===========================================================================
# SERVICES TRANSFERTS D'ARGENT
# ===========================================================================

def clean_transferts(xls):
    df = pd.read_excel(xls, sheet_name="SERVICES TRANSFERTS D'ARGENT", header=None)
    df = df.iloc[3:].reset_index(drop=True)
    df = df[[2, 3]]
    df.columns = ["banque_brut", "service"]
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)
    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])
    df["source_feuille"] = "SERVICES TRANSFERTS D'ARGENT"
    df["source_ligne"] = df.index + 4
    return df[["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu", "service"]]


# ===========================================================================
# ATMs
# ===========================================================================

def clean_atms(xls):
    df = pd.read_excel(xls, sheet_name="ATMs", header=0)
    df = _strip_cols(df)
    df = df.rename(columns={
        "Ville de collecte": "ville", "Province": "province", "Référence ATM": "reference",
        "Banque": "banque_brut", "Devise disponible": "devise_disponible",
        "Nombre de moniteurs": "nb_moniteurs", "Nombre moniteurs USD": "nb_moniteurs_usd",
        "Nombre moniteurs CDF": "nb_moniteurs_cdf",
    })
    df = df.dropna(subset=["banque_brut"]).reset_index(drop=True)
    df["banque"], df["banque_alias_reconnu"] = _clean_bank_col(df["banque_brut"])
    df["province"] = df["province"].apply(_normalize_place_name)
    df["ville"] = df["ville"].apply(_normalize_place_name)
    df["source_feuille"] = "ATMs"
    df["source_ligne"] = df.index + 2
    cols = ["source_feuille", "source_ligne", "banque", "banque_brut", "banque_alias_reconnu",
            "ville", "province", "reference", "devise_disponible",
            "nb_moniteurs", "nb_moniteurs_usd", "nb_moniteurs_cdf"]
    return df[cols]


# ===========================================================================
# SERVICES NON BANCAIRE (2 mini-tables qualitatives empilées)
# ===========================================================================

def clean_services_non_bancaire(xls):
    df = pd.read_excel(xls, sheet_name="SERVICES NON BANCAIRE", header=None)

    services = df.iloc[6:, [1, 2, 3]].copy()
    services.columns = ["banque_brut", "service_description", "traitement_specifique"]
    services = services.dropna(subset=["banque_brut"]).reset_index(drop=True)
    services["banque"], services["banque_alias_reconnu"] = _clean_bank_col(services["banque_brut"])
    services["source_feuille"] = "SERVICES NON BANCAIRE"

    rse = df.iloc[19:, [15, 16]].copy()
    rse.columns = ["banque_brut", "rse_description"]
    rse = rse.dropna(subset=["banque_brut"]).reset_index(drop=True)
    rse["banque"], rse["banque_alias_reconnu"] = _clean_bank_col(rse["banque_brut"])
    rse["source_feuille"] = "SERVICES NON BANCAIRE (RSE)"

    return services, rse


# ===========================================================================
# PACKS (mise en page matricielle : 4 banques en blocs de colonnes)
# ===========================================================================

_PACK_BLOCKS = [
    ("Rawbank", 0),
    ("Ecobank", 8),
    ("BGFI Bank", 14),
    ("BOA", 20),
]

_BULLET_FIELD_RE = re.compile(
    r"Cible|Co[uû]t|Produits?|Cartes?|Services? associ[ée]s?|Digital|Cr[ée]dits?|"
    r"Assurances?|Avantages?",
    re.IGNORECASE,
)


def _parse_pack_bullets(text):
    """Découpe un texte à puces '•  Champ : valeur' en dict {champ: valeur}."""
    if pd.isna(text):
        return {}
    parts = re.split(r"•\s*", str(text))
    out = {}
    for p in parts:
        p = p.strip().strip("\n").strip()
        if not p:
            continue
        m = re.match(r"([^:]{2,40}):\s*(.*)", p, re.DOTALL)
        if m:
            key = normalize_text(m.group(1)).lower()
            val = normalize_text(m.group(2).replace("\n", " "))
            out[key] = val
    return out


def clean_packs(xls):
    df = pd.read_excel(xls, sheet_name="PACKS", header=None)
    rows = []
    for bank_name, col_start in _PACK_BLOCKS:
        # les paires (nom du pack, description) alternent sur les lignes;
        # positions observées manuellement lors de l'exploration.
        for name_row in range(0, df.shape[0] - 1):
            desc_row = name_row + 1
            # cherche un nom de pack dans une fenêtre de colonnes du bloc
            name_val = None
            name_col_used = None
            for c in range(col_start, min(col_start + 8, df.shape[1])):
                v = df.iat[name_row, c] if name_row < df.shape[0] else None
                if pd.notna(v) and isinstance(v, str) and v.strip().lower().startswith("pack"):
                    name_val = v.strip()
                    name_col_used = c
                    break
            if name_val is None:
                continue
            desc_val = None
            for c in range(col_start, min(col_start + 8, df.shape[1])):
                v = df.iat[desc_row, c] if desc_row < df.shape[0] else None
                if pd.notna(v) and isinstance(v, str) and "Cible" in v:
                    desc_val = v
                    break
            fields = _parse_pack_bullets(desc_val)
            rows.append(dict(
                banque=bank_name, nom_pack=name_val,
                cible=fields.get("cible"), cout_raw=fields.get("coût") or fields.get("cout"),
                produits=fields.get("produits"), cartes=fields.get("cartes") or fields.get("carte"),
                digital=fields.get("digital"), credits=fields.get("crédits") or fields.get("credits"),
                assurances=fields.get("assurances"), avantages=fields.get("avantages"),
                description_brute=desc_val,
            ))
    out = pd.DataFrame(rows).drop_duplicates(subset=["banque", "nom_pack"]).reset_index(drop=True)
    cout = out["cout_raw"].apply(lambda x: parse_montant(x) if x else parse_montant(None))
    out["cout_mensuel_montant"] = cout.apply(lambda d: d["montant_min"])
    out["cout_mensuel_devise"] = cout.apply(lambda d: d["devise"])
    out["source_feuille"] = "PACKS"
    return out


# ===========================================================================
# CREDITS P. P (Particuliers) - banques en LIGNES, types de crédit en blocs
# de colonnes (ligne 0 = type, ligne 1 = sous-champ, répété toutes les 4 cols).
# ===========================================================================

def clean_credits_pp(xls):
    df = pd.read_excel(xls, sheet_name="CREDITS P. P", header=None)
    ncols = df.shape[1]
    row0 = df.iloc[0].ffill()
    row1 = df.iloc[1]
    data = df.iloc[2:].reset_index(drop=True)

    blocks = []
    cur_label, start = None, 1
    for col in range(1, ncols):
        label = row0.iloc[col]
        if pd.isna(label):
            continue
        if label != cur_label:
            if cur_label is not None:
                blocks.append((cur_label, start, col - 1))
            cur_label, start = label, col
    if cur_label is not None:
        blocks.append((cur_label, start, ncols - 1))

    records = []
    for i in range(len(data)):
        bank_raw = data.iat[i, 0]
        if pd.isna(bank_raw):
            continue
        for label, c0, c1 in blocks:
            rec = dict(banque_brut=bank_raw, credit_type=normalize_text(label))
            has_value = False
            for c in range(c0, c1 + 1):
                field = row1.iloc[c]
                if pd.isna(field):
                    continue
                fn = normalize_text(field).lower()
                val = data.iat[i, c]
                if pd.notna(val):
                    has_value = True
                if "taux" in fn:
                    rec["taux_raw"] = val
                elif "dur" in fn:
                    rec["duree_raw"] = val
                elif "montant" in fn:
                    rec["montant_raw"] = val
                elif "condition" in fn or "garantie" in fn:
                    rec["conditions_raw"] = val
                elif "description" in fn:
                    rec["description_raw"] = val
            if has_value:
                records.append(rec)

    out = pd.DataFrame(records)
    for c in ["taux_raw", "duree_raw", "montant_raw", "conditions_raw", "description_raw"]:
        if c not in out.columns:
            out[c] = None
    out["banque"], out["banque_alias_reconnu"] = _clean_bank_col(out["banque_brut"])

    taux = out["taux_raw"].apply(parse_taux)
    out["taux_min"] = taux.apply(lambda d: d["taux_min"])
    out["taux_max"] = taux.apply(lambda d: d["taux_max"])
    out["taux_periode"] = taux.apply(lambda d: d["periode"])
    out["taux_multi_devise"] = taux.apply(lambda d: d["multi_devise"])
    out["taux_suspect"] = taux.apply(lambda d: d["possible_non_taux"])

    montant = out["montant_raw"].apply(lambda x: parse_montant(x))
    out["montant_min"] = montant.apply(lambda d: d["montant_min"])
    out["montant_max"] = montant.apply(lambda d: d["montant_max"])
    out["montant_devise"] = montant.apply(lambda d: d["devise"])
    out["montant_statut"] = montant.apply(lambda d: d["statut"])

    out["taxonomie"] = "standard_pp"
    out["source_feuille"] = "CREDITS P. P"
    cols = ["source_feuille", "banque", "banque_brut", "banque_alias_reconnu", "credit_type", "taxonomie",
            "taux_min", "taux_max", "taux_periode", "taux_multi_devise", "taux_suspect", "taux_raw",
            "montant_min", "montant_max", "montant_devise", "montant_statut", "montant_raw",
            "duree_raw", "conditions_raw", "description_raw"]
    return out[cols]


# ===========================================================================
# CREDITS P.M (Entreprises) - structure HYBRIDE :
#   - 8 banques suivent une taxonomie commune de 20 types de crédit (lignes,
#     col 2), avec leurs propres colonnes (Taux/Durée/Montant/Garanties/
#     Conditions/Observations[/Explications]) en blocs.
#   - 3 banques (EQUITY BCDC, ECOBANK, UBA) ont leur PROPRE liste de produits,
#     non alignée sur la taxonomie commune -> traitées à part, avec un
#     drapeau taxonomie='banque_propre' pour ne jamais les confondre avec
#     un même "type de crédit" chez une autre banque sans vérification.
# ===========================================================================

_PM_REGIME_A_BLOCKS = [
    ("Rawbank", 3, 9),
    ("Standard Bank", 10, 15),
    ("Citi Bank", 16, 21),
    ("TMB", 22, 27),
    ("BOA", 28, 33),
    ("Sofibanque", 34, 39),
    ("First Bank DRC", 40, 45),
    ("Access Bank", 46, 51),
]

_PM_REGIME_B_BLOCKS = [
    ("Equity BCDC", 55, 59),
    ("Ecobank", 60, 68),
    ("UBA", 69, 73),
]


def _pm_field_bucket(field_name_lower):
    if "taux" in field_name_lower:
        return "taux_raw"
    if "dur" in field_name_lower or "matur" in field_name_lower or "délai" in field_name_lower or "delai" in field_name_lower or "remboursement" in field_name_lower:
        return "duree_raw"
    if "montant" in field_name_lower:
        return "montant_raw"
    if "garantie" in field_name_lower or "sûreté" in field_name_lower or "surete" in field_name_lower:
        return "garanties_raw"
    if "condition" in field_name_lower:
        return "conditions_raw"
    if "observation" in field_name_lower:
        return "observations_raw"
    if "explication" in field_name_lower:
        return "explications_raw"
    if "type" in field_name_lower or "produit" in field_name_lower or "financement" in field_name_lower or "segment" in field_name_lower:
        return "credit_type"
    return None


def clean_credits_pm(xls):
    df = pd.read_excel(xls, sheet_name="CREDITS P.M ", header=None)
    row1 = df.iloc[1]
    row2 = df.iloc[2]

    records = []

    # --- Régime A : taxonomie commune (col 2 = type de crédit, lignes 4-23) ---
    for bank_name, c0, c1 in _PM_REGIME_A_BLOCKS:
        fields = {}
        for c in range(c0, c1 + 1):
            f = row1.iloc[c]
            if pd.notna(f):
                bucket = _pm_field_bucket(normalize_text(f).lower())
                if bucket:
                    fields[c] = bucket
        for i in range(4, 24):
            credit_type = df.iat[i, 2]
            if pd.isna(credit_type):
                continue
            rec = dict(banque_brut=bank_name, credit_type=normalize_text(credit_type),
                       taxonomie="standard_pm")
            has_val = False
            for c, bucket in fields.items():
                val = df.iat[i, c]
                if pd.notna(val):
                    has_val = True
                    rec[bucket] = val
            if has_val:
                records.append(rec)

    # --- Régime B : chaque banque a sa propre liste de produits ---
    for bank_name, c0, c1 in _PM_REGIME_B_BLOCKS:
        fields = {}
        for c in range(c0, c1 + 1):
            f = row2.iloc[c]
            if pd.notna(f):
                bucket = _pm_field_bucket(normalize_text(f).lower())
                if bucket:
                    fields[c] = bucket
        for i in range(3, df.shape[0]):
            rec = dict(banque_brut=bank_name, taxonomie="banque_propre")
            has_val = False
            for c, bucket in fields.items():
                val = df.iat[i, c]
                if pd.notna(val):
                    has_val = True
                    rec[bucket] = val
            if has_val and rec.get("credit_type"):
                records.append(rec)

    out = pd.DataFrame(records)
    for c in ["taux_raw", "duree_raw", "montant_raw", "conditions_raw", "garanties_raw",
              "observations_raw", "explications_raw", "credit_type"]:
        if c not in out.columns:
            out[c] = None
    out["banque"], out["banque_alias_reconnu"] = _clean_bank_col(out["banque_brut"])
    out["credit_type"] = out["credit_type"].apply(
        lambda v: normalize_text(v) if pd.notna(v) else None
    )

    taux = out["taux_raw"].apply(parse_taux)
    out["taux_min"] = taux.apply(lambda d: d["taux_min"])
    out["taux_max"] = taux.apply(lambda d: d["taux_max"])
    out["taux_periode"] = taux.apply(lambda d: d["periode"])
    out["taux_multi_devise"] = taux.apply(lambda d: d["multi_devise"])
    out["taux_suspect"] = taux.apply(lambda d: d["possible_non_taux"])

    montant = out["montant_raw"].apply(lambda x: parse_montant(x))
    out["montant_min"] = montant.apply(lambda d: d["montant_min"])
    out["montant_max"] = montant.apply(lambda d: d["montant_max"])
    out["montant_devise"] = montant.apply(lambda d: d["devise"])
    out["montant_statut"] = montant.apply(lambda d: d["statut"])

    out["source_feuille"] = "CREDITS P.M"
    cols = ["source_feuille", "banque", "banque_brut", "banque_alias_reconnu", "credit_type", "taxonomie",
            "taux_min", "taux_max", "taux_periode", "taux_multi_devise", "taux_suspect", "taux_raw",
            "montant_min", "montant_max", "montant_devise", "montant_statut", "montant_raw",
            "duree_raw", "conditions_raw", "garanties_raw", "observations_raw", "explications_raw"]
    return out[cols]
