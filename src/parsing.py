"""
Fonctions de parsing robustes pour les cellules texte hétérogènes du
classeur "Produits et services bancaires RDC".

Chaque fonction retourne un dict avec :
  - une valeur numérique exploitable quand c'est possible,
  - le texte brut original (toujours conservé pour audit),
  - un statut / drapeau d'ambiguïté quand le parsing n'est pas fiable
    à 100% (jamais une devinette silencieuse sur la devise ou le montant).

Lancer `python src/parsing.py` exécute les auto-tests sur des exemples
réels extraits du fichier source.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# Normalisation de texte
# ---------------------------------------------------------------------------

_DASH_CHARS = "‐‑‒–—―-"
_SPACE_CHARS = "   ​"  # nbsp, narrow nbsp, thin space, ZWSP


def normalize_text(s):
    """Nettoie espaces insécables/zero-width et tirets multiples -> '-'."""
    if s is None:
        return ""
    s = str(s)
    s = unicodedata.normalize("NFKC", s)
    for ch in _SPACE_CHARS:
        s = s.replace(ch, " ")
    for ch in _DASH_CHARS:
        s = s.replace(ch, "-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


# ---------------------------------------------------------------------------
# Détection de devise
# ---------------------------------------------------------------------------

CURRENCY_PATTERNS = [
    ("USD", re.compile(r"\bUSD\b|\$")),
    ("CDF", re.compile(r"\bCDF\b|\bFC\b")),
    ("EUR", re.compile(r"\bEUR\b|€")),
    ("GBP", re.compile(r"\bGBP\b|£")),
    ("CFA", re.compile(r"\bCFA\b|\bXAF\b|\bXOF\b")),
]


def detect_currencies(text):
    """Retourne la liste (ordonnée par 1ère apparition) des devises détectées dans le texte brut."""
    t = normalize_text(text)
    found = []
    for code, pat in CURRENCY_PATTERNS:
        m = pat.search(t)
        if m:
            found.append((m.start(), code))
    found.sort(key=lambda x: x[0])
    seen = []
    for _, code in found:
        if code not in seen:
            seen.append(code)
    return seen


# ---------------------------------------------------------------------------
# Parsing de nombres (locale FR/US mêlées)
# ---------------------------------------------------------------------------

def _clean_number_token(tok):
    """
    Convertit un token numérique brut (espaces/points/virgules mêlés) en float.
    Hypothèse (documentée) : dans les colonnes MONTANT, un point suivi
    d'exactement 3 chiffres est un séparateur de milliers ("42.750" -> 42750),
    jamais une décimale (aucun montant en $ ou CDF n'a 3 décimales dans ce
    fichier). Une virgule suivie de 1-2 chiffres est une décimale.
    """
    tok = tok.strip()
    tok = re.sub(r"[   ]", "", tok)  # espaces = milliers
    has_comma = "," in tok
    has_dot = "." in tok
    if has_comma and has_dot:
        tok = tok.replace(".", "").replace(",", ".")
    elif has_comma and not has_dot:
        parts = tok.split(",")
        if len(parts[-1]) in (1, 2) and len(parts) == 2:
            tok = tok.replace(",", ".")
        else:
            tok = tok.replace(",", "")
    elif has_dot and not has_comma:
        parts = tok.split(".")
        if len(parts) == 2 and len(parts[-1]) == 3:
            tok = tok.replace(".", "")
        # sinon: on laisse le point comme séparateur décimal (ex: 4.5)
    try:
        return float(tok)
    except ValueError:
        return None


_NUM_RE = re.compile(r"\d[\d .,  ]*\d|\d")


def _extract_numbers(text):
    """Extrait tous les nombres (dans l'ordre) d'un texte déjà normalisé."""
    out = []
    for m in _NUM_RE.finditer(text):
        val = _clean_number_token(m.group())
        if val is not None:
            out.append(val)
    return out


# ---------------------------------------------------------------------------
# Parsing des montants (dépôt minimum, prix carte, frais...)
# ---------------------------------------------------------------------------

FREE_WORDS = re.compile(
    r"\bgratuit(e)?s?\b|\baucun\b|\bfranco\b|^-$|^—$|^0\$?$", re.IGNORECASE
)
NOT_AVAILABLE_WORDS = re.compile(
    r"ne dispose pas|n[’']est pas propos|non disponible|indisponible",
    re.IGNORECASE,
)
UNKNOWN_WORDS = re.compile(
    r"pas d[’']information|non pr[ée]cis[ée]|non indiqu[ée]", re.IGNORECASE
)
NEGOTIABLE_WORDS = re.compile(
    r"n[ée]goci|montant facultatif|discutable|d[ée]pend|selon|"
    r"\ba d[ée]finir\b|varie", re.IGNORECASE
)
STARTING_FROM_WORDS = re.compile(r"a partir de|à partir de", re.IGNORECASE)
CEILING_WORDS = re.compile(r"jusqu['’]?\s*[aà]|maximum|\bmax\b|plafond", re.IGNORECASE)
TVA_WORDS = re.compile(r"\btva\b|\bvat\b|\bhtva\b", re.IGNORECASE)
RANGE_WORDS = re.compile(r"\bentre\b|\bde\b.*\b[àa]\b", re.IGNORECASE)
# Montant exprimé comme une formule (% du salaire, du CA, de la valeur du bien...)
# plutôt qu'une somme fixe : les nombres qu'on y trouverait (ex. "20-40% salaire")
# ne sont PAS des montants en devise, il ne faut jamais les traiter comme tels.
FORMULA_WORDS = re.compile(
    r"%|salaire|chiffre d[’']affaires|valeur d[ue].{0,15}(véhicule|bien|propriété|actif)"
    r"|co[uû]t de l[’']",
    re.IGNORECASE,
)


def parse_montant(raw, declared_devise=None):
    """
    Parse une cellule de montant (dépôt minimum, prix, frais...).

    Retourne un dict :
      montant_min, montant_max : float ou None
      devise : code devise détecté dans le texte lui-même (prioritaire)
      devise_declaree : la devise annoncée en colonne "Devise" (si fournie)
      devise_ambigue : True si la devise détectée dans le texte diffère de
                        la devise déclarée, ou si aucune devise n'est détectée
      statut : 'exact' | 'a_partir_de' | 'plage' | 'gratuit' | 'indisponible'
               | 'negociable' | 'inconnu' | 'vide'
      raw : texte original
    """
    raw_str = raw
    if raw is None or (isinstance(raw, float) and raw != raw):  # NaN
        return dict(
            montant_min=None, montant_max=None, devise=None,
            devise_declaree=declared_devise, devise_ambigue=False,
            statut="vide", raw=raw_str,
        )

    t = normalize_text(raw)
    if t == "":
        return dict(
            montant_min=None, montant_max=None, devise=None,
            devise_declaree=declared_devise, devise_ambigue=False,
            statut="vide", raw=raw_str,
        )

    devises = detect_currencies(t)
    devise = devises[0] if devises else None

    declared_norm = None
    if declared_devise:
        declared_norm = detect_currencies(str(declared_devise))

    devise_ambigue = False
    if devise is None:
        devise_ambigue = True
    elif declared_norm and devise not in declared_norm:
        devise_ambigue = True

    # statuts textuels prioritaires (pas de nombre fiable à en tirer)
    if NOT_AVAILABLE_WORDS.search(t):
        return dict(
            montant_min=None, montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="indisponible", raw=raw_str,
        )
    if FREE_WORDS.search(t):
        return dict(
            montant_min=0.0, montant_max=0.0, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="gratuit", raw=raw_str,
        )
    if UNKNOWN_WORDS.search(t):
        return dict(
            montant_min=None, montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="inconnu", raw=raw_str,
        )

    # Formule (% du salaire, du CA, de la valeur du bien...) : les chiffres
    # présents ne sont pas une somme en devise, on ne les extrait pas comme tels.
    if FORMULA_WORDS.search(t):
        return dict(
            montant_min=None, montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="formule", raw=raw_str,
        )

    numbers = _extract_numbers(t)

    if NEGOTIABLE_WORDS.search(t) and not numbers:
        return dict(
            montant_min=None, montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="negociable", raw=raw_str,
        )

    if not numbers:
        return dict(
            montant_min=None, montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="inconnu", raw=raw_str,
        )

    if STARTING_FROM_WORDS.search(t):
        return dict(
            montant_min=numbers[0], montant_max=None, devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="a_partir_de", raw=raw_str,
        )

    if CEILING_WORDS.search(t) and len(numbers) == 1:
        return dict(
            montant_min=None, montant_max=numbers[0], devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="plafond", raw=raw_str,
        )

    # "25$+4$ TVA" ou "35 USD (30 USD + TVA)" : le 2e nombre est une taxe qui
    # s'ADDITIONNE au 1er, ce n'est jamais une plage min/max. Le 1er nombre
    # rencontré est systématiquement le prix affiché (TTC quand il est suivi
    # d'une décomposition entre parenthèses, HT sinon) -> on ne garde QUE lui,
    # jamais min(prix, taxe) qui ferait passer la taxe pour "le prix".
    if TVA_WORDS.search(t) and len(numbers) >= 2:
        return dict(
            montant_min=numbers[0], montant_max=numbers[0], devise=devise,
            devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
            statut="exact_hors_ou_avec_tva", raw=raw_str,
        )

    if len(numbers) >= 2:
        return dict(
            montant_min=min(numbers[:2]), montant_max=max(numbers[:2]),
            devise=devise, devise_declaree=declared_devise,
            devise_ambigue=devise_ambigue, statut="plage", raw=raw_str,
        )

    return dict(
        montant_min=numbers[0], montant_max=numbers[0], devise=devise,
        devise_declaree=declared_devise, devise_ambigue=devise_ambigue,
        statut="exact", raw=raw_str,
    )


# ---------------------------------------------------------------------------
# Parsing des taux (%)
# ---------------------------------------------------------------------------

PERIOD_MOIS = re.compile(r"/\s*mois|\bmensuel", re.IGNORECASE)
PERIOD_AN = re.compile(r"/\s*an\b|\bl['’]an\b|\bannuel", re.IGNORECASE)

# Une plage "14-20%" ou le signe % n'est accole qu'au 2e nombre
_PCT_RANGE_RE = re.compile(r"(\d[\d .,]*\d|\d)\s*-\s*(\d[\d .,]*\d|\d)\s*%")
_PCT_SINGLE_RE = re.compile(r"(\d[\d .,]*\d|\d)\s*%")
# Fraction deja exprimee entre 0 et 1, sans signe % (ex: "0.025" == 2.5%)
_FRACTION_RE = re.compile(r"^0[.,]\d+$")
# Un % trouvé dans une colonne "Taux" qui parle en fait d'un ratio de
# couverture / financement (ex: "jusqu'à 70-90% du coût de l'actif") et non
# d'un taux d'intérêt : le chiffre existe mais ne doit pas être comparé à
# un vrai taux sans vérification manuelle.
NON_RATE_HINT = re.compile(
    r"couvrir|du co[uû]t|valeur d[ue]|du prix|de l['’]actif|de l['’][ée]quipement|"
    r"du v[ée]hicule|de la propri[ée]t[ée]|du march[ée]|de la commande",
    re.IGNORECASE,
)


def parse_taux(raw):
    """
    Parse une cellule de taux d'intérêt.

    Retourne dict : taux_min, taux_max (en % - float), periode
    ('mois'|'an'|None), multi_devise (True si le texte mentionne plusieurs
    devises avec des taux différents, ce qui rend un taux_min/max global
    trompeur -> à vérifier manuellement), raw.
    """
    if raw is None or (isinstance(raw, float) and raw != raw):
        return dict(taux_min=None, taux_max=None, periode=None,
                     multi_devise=False, statut="vide", raw=raw,
                     possible_non_taux=False)

    t = normalize_text(raw)
    if t == "" or t in ("-", "—"):
        return dict(taux_min=None, taux_max=None, periode=None,
                     multi_devise=False, statut="vide", raw=raw,
                     possible_non_taux=False)

    periode = None
    if PERIOD_MOIS.search(t):
        periode = "mois"
    elif PERIOD_AN.search(t):
        periode = "an"

    multi_devise = len(detect_currencies(t)) > 1

    values = []
    # 1) plages "14-20%" : le % n'est parfois accolé qu'au 2e nombre
    for m in _PCT_RANGE_RE.finditer(t):
        for g in (m.group(1), m.group(2)):
            val = _clean_number_token(g)
            if val is not None:
                values.append(val)
    # 2) nombres % restants, hors plages déjà consommées
    masked = _PCT_RANGE_RE.sub(" ", t)
    for m in _PCT_SINGLE_RE.finditer(masked):
        val = _clean_number_token(m.group(1))
        if val is not None:
            values.append(val)

    if values:
        return dict(
            taux_min=min(values), taux_max=max(values), periode=periode,
            multi_devise=multi_devise,
            statut="plage" if len(values) > 1 else "exact", raw=raw,
            possible_non_taux=bool(NON_RATE_HINT.search(t)),
        )

    # 3) Cas "0.025" (fraction déjà exprimée, sans signe %)
    if _FRACTION_RE.match(t):
        val = float(t.replace(",", ".")) * 100
        return dict(taux_min=val, taux_max=val, periode=periode,
                     multi_devise=multi_devise, statut="exact_fraction",
                     raw=raw, possible_non_taux=False)

    if NEGOTIABLE_WORDS.search(t) or UNKNOWN_WORDS.search(t):
        return dict(taux_min=None, taux_max=None, periode=periode,
                     multi_devise=multi_devise, statut="negociable", raw=raw,
                     possible_non_taux=False)

    return dict(taux_min=None, taux_max=None, periode=periode,
                multi_devise=multi_devise, statut="inconnu", raw=raw,
                possible_non_taux=False)


# ---------------------------------------------------------------------------
# Frais mixtes (ex: "3% du montant+3$+ TVA" sur un retrait ATM) : peut
# contenir à la fois une composante % et une composante montant fixe.
# ---------------------------------------------------------------------------

_AMOUNT_WITH_CCY_RE = re.compile(
    r"(\d[\d .,]*\d|\d)\s*(\$|USD|CDF|EUR)", re.IGNORECASE
)


def parse_frais_mixte(raw):
    """Extrait séparément la composante % et la composante montant fixe d'une cellule de frais."""
    if raw is None or (isinstance(raw, float) and raw != raw):
        return dict(taux_min=None, taux_max=None, montant_fixe=None,
                     devise_fixe=None, raw=raw)
    t = normalize_text(raw)
    pct = parse_taux(t)
    montant_fixe = None
    devise_fixe = None
    m = _AMOUNT_WITH_CCY_RE.search(t)
    if m:
        montant_fixe = _clean_number_token(m.group(1))
        dev_tok = m.group(2).upper()
        devise_fixe = "USD" if dev_tok == "$" else dev_tok
    return dict(
        taux_min=pct["taux_min"], taux_max=pct["taux_max"],
        montant_fixe=montant_fixe, devise_fixe=devise_fixe, raw=raw,
    )


# ---------------------------------------------------------------------------
# Normalisation des noms de banques (graphies multiples -> nom canonique)
# ---------------------------------------------------------------------------

_BANK_ALIASES = [
    (re.compile(r"access", re.IGNORECASE), "Access Bank"),
    (re.compile(r"afriland", re.IGNORECASE), "Afriland First Bank"),
    (re.compile(r"bgfi", re.IGNORECASE), "BGFI Bank"),
    # UBA avant BOA : "United Bank of Africa (UBA)" contient "Bank of Africa"
    (re.compile(r"\buba\b|united\s*bank\s*of\s*africa", re.IGNORECASE), "UBA"),
    (re.compile(r"\bboa\b|bank\s*of\s*africa", re.IGNORECASE), "BOA"),
    (re.compile(r"\bcrdb\b", re.IGNORECASE), "CRDB Bank"),
    (re.compile(r"\becobank\b", re.IGNORECASE), "Ecobank"),
    (re.compile(r"\bequity", re.IGNORECASE), "Equity BCDC"),
    (re.compile(r"first\s*bank", re.IGNORECASE), "First Bank DRC"),
    (re.compile(r"\brawbank\b", re.IGNORECASE), "Rawbank"),
    (re.compile(r"sofibanque|\bsofi\b", re.IGNORECASE), "Sofibanque"),
    (re.compile(r"solidaire", re.IGNORECASE), "Solidaire Banque"),
    (re.compile(r"standard\s*bank", re.IGNORECASE), "Standard Bank"),
    (re.compile(r"\btmb\b|trust\s*merchant", re.IGNORECASE), "TMB"),
    (re.compile(r"\bciti\b", re.IGNORECASE), "Citi Bank"),
]


def canonical_bank(raw):
    """Normalise une graphie de banque (casse, sigles, suffixes) vers un nom canonique unique.
    Retourne (nom_canonique, matched: bool). Si aucun alias ne matche, renvoie le texte
    nettoyé tel quel avec matched=False (à vérifier manuellement)."""
    if raw is None or (isinstance(raw, float) and raw != raw):
        return None, False
    t = normalize_text(raw)
    if t == "":
        return None, False
    for pattern, canonical in _BANK_ALIASES:
        if pattern.search(t):
            return canonical, True
    return t, False


# ---------------------------------------------------------------------------
# Auto-tests sur exemples réels du fichier
# ---------------------------------------------------------------------------

_MONTANT_TESTS = [
    ("10 $", "USD/CDF", 10.0, 10.0, "USD", "exact"),
    ("100$", "USD/CDF", 100.0, 100.0, "USD", "exact"),
    ("A partir de 1$", "USD/EUR/CDF", 1.0, None, "USD", "a_partir_de"),
    ("Montant facultatif", "USD, CDF", None, None, None, "negociable"),
    ("Ne dispose pas de cette offre", "USD/CDF...", None, None, None, "indisponible"),
    ("Entre 10 et 100 $", "USD/CDF", 10.0, 100.0, "USD", "plage"),
    ("1000 $ ou équivalent en CDF", "USD, CDF", 1000.0, 1000.0, "USD", "exact"),
    ("16 000 CDF ou l’équivalent en USD", "USD/CDF", 16000.0, 16000.0, "CDF", "exact"),
    ("100 $ou équivalent en CDF", "USD, CDF", 100.0, 100.0, "USD", "exact"),
    ("42.750 CDF", None, 42750.0, 42750.0, "CDF", "exact"),
    ("Gratuit", None, 0.0, 0.0, None, "gratuit"),
    ("Aucun", None, 0.0, 0.0, None, "gratuit"),
    ("-", None, 0.0, 0.0, None, "gratuit"),
    ("Pas d’information", None, None, None, None, "inconnu"),
    ("67 500 CDF", "USD", 67500.0, 67500.0, "CDF", "exact"),
]

_TAUX_TESTS = [
    ("1,5%/ l'an", 1.5, 1.5, "an"),
    ("0.025", 2.5, 2.5, None),
    ("4% l’an", 4.0, 4.0, "an"),
    ("3,25% l’an", 3.25, 3.25, "an"),
    ("14–20% / an", 14.0, 20.0, "an"),
    ("1,25%(USD) et 4,25% (CDF)", 1.25, 4.25, None),
    ("2,5% à 6% selon la durée choisie", 2.5, 6.0, None),
]


def _run_self_tests():
    print("== Tests parse_montant ==")
    n_fail = 0
    for raw, devise_col, exp_min, exp_max, exp_dev, exp_statut in _MONTANT_TESTS:
        r = parse_montant(raw, devise_col)
        ok = (
            r["montant_min"] == exp_min
            and r["montant_max"] == exp_max
            and r["devise"] == exp_dev
            and r["statut"] == exp_statut
        )
        flag = "OK" if ok else "FAIL"
        if not ok:
            n_fail += 1
        print(f"[{flag}] {raw!r:45s} -> {r}")

    print("\n== Tests parse_taux ==")
    for raw, exp_min, exp_max, exp_periode in _TAUX_TESTS:
        r = parse_taux(raw)
        ok = r["taux_min"] == exp_min and r["taux_max"] == exp_max
        flag = "OK" if ok else "FAIL"
        if not ok:
            n_fail += 1
        print(f"[{flag}] {raw!r:45s} -> {r}")

    print(f"\n{'TOUT OK' if n_fail == 0 else str(n_fail) + ' ECHEC(S)'}")
    return n_fail == 0


if __name__ == "__main__":
    import sys
    ok = _run_self_tests()
    sys.exit(0 if ok else 1)
