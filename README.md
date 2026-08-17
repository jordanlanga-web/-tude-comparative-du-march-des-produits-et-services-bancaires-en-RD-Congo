# Produits & services bancaires RDC — pipeline & dashboard

Comparatif de l'offre bancaire congolaise (13 banques) construit à partir du
fichier source `Produits _et_services bancaires RDC _vf.xlsx`.

## Structure du projet

```
config.py                    Paramètres (taux de change, chemins...)
src/
  parsing.py                 Fonctions de parsing robustes (montants, taux,
                              devises, noms de banques) + auto-tests
  clean_sheets.py             Nettoyage feuille par feuille du classeur Excel
  build_dataset.py            Orchestrateur : génère tous les CSV
data/
  processed/                 CSV propres, un fichier par thématique
  flags/a_verifier.csv        Cas ambigus détectés (à relire manuellement)
dashboard/
  app.py                     Dashboard Streamlit
```

## Installation

```bash
pip install -r requirements.txt
```

## 1. Régénérer les données

À chaque fois que le fichier Excel source change (ou que tu modifies
`config.py`, par exemple le taux de change USD/CDF) :

```bash
python src/build_dataset.py
```

Cela relit le classeur, nettoie chaque feuille et régénère tous les fichiers
dans `data/processed/` et `data/flags/`. Vérifie d'abord que le fichier Excel
n'est pas ouvert dans Excel (sinon la lecture peut échouer sous Windows).

Pour changer le taux de change utilisé dans les comparaisons inter-devises
(USD ↔ CDF), édite `USD_TO_CDF` dans `config.py` puis relance le script.

## 2. Lancer le dashboard

```bash
streamlit run dashboard/app.py
```

Le dashboard lit les CSV dans `data/processed/` (mis en cache par
Streamlit — s'il ne reflète pas tes derniers changements, relance
`build_dataset.py` puis rafraîchis la page ou redémarre `streamlit run`).

## Ce qui est couvert

12 des 13 feuilles du classeur sont nettoyées et exploitables :
Comptes bancaires, Cartes bancaires, Packs, Portefeuille électronique,
Assurances, Crédits particuliers, Crédits entreprises, Chèques & OP,
Placement, Transferts d'argent, Services non bancaires, ATMs.

**La feuille "AUTRES"** (grilles tarifaires complètes de plusieurs banques
collées brut dans des blocs de colonnes disjoints, sans structure commune)
est volontairement **exclue** de cette version — elle nécessite une
validation manuelle bloc par bloc avant tout traitement automatisé.

## Hypothèses de nettoyage à connaître

- **Taux de change** : 1 USD = 2 300 CDF par défaut (`config.py`), utilisé
  uniquement pour permettre un classement entre lignes cotées dans des
  devises différentes. Chaque ligne garde son montant natif et sa devise
  détectée — rien n'est perdu si tu changes le taux.
- **Devise détectée vs devise déclarée** : la colonne "Devise" du fichier
  source n'est pas toujours fiable (ex. certaines banques annoncent
  "USD/CDF" mais indiquent un montant en CDF pur). Le parseur fait
  confiance en priorité à la devise trouvée **dans le texte du montant
  lui-même**, et marque `*_devise_ambigue = True` en cas de désaccord ou
  d'absence de devise détectable. **Ces cas ne sont jamais résolus par une
  supposition** — ils sont listés dans `data/flags/a_verifier.csv` et dans
  l'onglet "Données à vérifier" du dashboard.
- **Formules non-montants** : les valeurs du type "20-40% du salaire" ou
  "jusqu'à 90% du coût de l'actif" dans une colonne de montant sont
  détectées et marquées `statut = "formule"` plutôt que d'être lues comme
  un montant fixe en devise.
- **CREDITS P.M (entreprises)** : structure hybride. 8 banques suivent une
  taxonomie commune de 20 types de crédit (colonne `taxonomie =
  standard_pm`) ; EQUITY BCDC, ECOBANK et UBA utilisent leur propre liste de
  produits (colonne `taxonomie = banque_propre`) — **ne jamais comparer un
  "type de crédit" de ces 3 banques à celui d'une autre sans relire le
  libellé exact**, les catégories ne sont pas garanties équivalentes.
- **Segment client (comptes)** : dérivé de la combinaison des colonnes
  "Personne" et "Type de compte" (et non de "Personne" seule), car les
  segments Société/Établissement/ONG sont en réalité encodés dans la
  colonne "Type de compte" pour les personnes morales.
- **Noms de banques** : normalisés vers 15 noms canoniques
  (`parsing.canonical_bank`) pour permettre les comparaisons inter-feuilles
  malgré les graphies multiples ("BOA" / "Bank of Africa (BOA)" / "BOA
  RDC"...). Toute graphie non reconnue par la table d'alias serait listée
  dans le rapport de flags (aucune actuellement).

## Relire les cas ambigus

`data/flags/a_verifier.csv` (aussi visible dans l'onglet "Données à
vérifier" du dashboard) liste chaque ligne où le parsing n'a **pas** deviné
silencieusement : devise incertaine, taux qui pourrait en réalité être un
ratio de couverture plutôt qu'un taux d'intérêt, segment client atypique.
Ces lignes restent incluses dans les tableaux (pour ne rien cacher) mais
sont marquées pour relecture avant de baser une décision dessus.

## Tester le parsing

```bash
python src/parsing.py
```

Fait tourner les auto-tests sur des exemples réels extraits du fichier
source (formats de montant/taux hétérogènes). Utile après toute
modification de `src/parsing.py`.
