"""
Dashboard - Produits et services bancaires RDC.

Lancer avec :
    streamlit run dashboard/app.py

Les données proviennent de data/processed/*.csv, générées par
src/build_dataset.py. Si le fichier Excel source change, relancer d'abord
`python src/build_dataset.py` puis recharger cette page (les CSV sont mis
en cache par Streamlit et invalidés automatiquement si les fichiers changent).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config as cfg

st.set_page_config(
    page_title="Produits bancaires RDC",
    page_icon="🏦",
    layout="wide",
)

PALETTE = px.colors.qualitative.Set2


# ---------------------------------------------------------------------------
# Chargement des données
# ---------------------------------------------------------------------------

@st.cache_data
def load_csv(name):
    path = cfg.PROCESSED_DIR / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


consolide = load_csv("produits_consolides.csv")
comptes = load_csv("comptes_bancaires.csv")
cartes = load_csv("cartes_bancaires.csv")
credits_pp = load_csv("credits_particuliers.csv")
credits_pm = load_csv("credits_entreprises.csv")
placement = load_csv("placement.csv")
packs = load_csv("packs.csv")
portefeuille = load_csv("portefeuille_electronique.csv")
atms = load_csv("atms.csv")
transferts = load_csv("transferts_argent.csv")
assurances = load_csv("assurances.csv")
flags = load_csv("a_verifier.csv") if (cfg.FLAGS_DIR / "a_verifier.csv").exists() else pd.DataFrame()
if flags.empty:
    fp = cfg.FLAGS_DIR / "a_verifier.csv"
    if fp.exists():
        flags = pd.read_csv(fp)

ALL_BANKS = sorted(consolide["banque"].dropna().unique()) if not consolide.empty else []

st.title("🏦 Produits et services bancaires - RDC")
st.caption(
    f"Comparatif construit à partir de {len(ALL_BANKS)} banques · "
    f"taux de change utilisé pour les comparaisons inter-devises : "
    f"**1 USD = {cfg.USD_TO_CDF:,.0f} CDF** (modifiable dans `config.py`)"
)

if consolide.empty:
    st.error(
        "Aucune donnée trouvée dans data/processed/. "
        "Lance d'abord `python src/build_dataset.py`."
    )
    st.stop()

tabs = st.tabs([
    "Vue d'ensemble", "Comptes bancaires", "Cartes bancaires",
    "Crédits", "Épargne & placement", "Digital & réseau",
    "Vision transversale", "Données à vérifier",
])


# ---------------------------------------------------------------------------
# Onglet 1 - Vue d'ensemble
# ---------------------------------------------------------------------------

with tabs[0]:
    st.subheader("Vue d'ensemble du catalogue")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Banques comparées", len(ALL_BANKS))
    c2.metric("Produits consolidés", len(consolide))
    c3.metric("Catégories de produits", consolide["categorie"].nunique())
    c4.metric("Cas ambigus signalés", int(flags.shape[0]) if not flags.empty else 0)

    st.markdown("#### Nombre de produits répertoriés par banque et catégorie")
    pivot = (
        consolide.groupby(["banque", "categorie"]).size().reset_index(name="nb")
    )
    fig = px.bar(
        pivot, x="banque", y="nb", color="categorie", barmode="stack",
        color_discrete_sequence=PALETTE,
        labels={"nb": "Nombre de produits", "banque": "Banque", "categorie": "Catégorie"},
    )
    fig.update_layout(xaxis_tickangle=-40, height=480)
    st.plotly_chart(fig, width="stretch")

    st.markdown("#### Répartition des catégories de produits")
    fig2 = px.pie(
        consolide, names="categorie", color_discrete_sequence=PALETTE, hole=0.45,
    )
    st.plotly_chart(fig2, width="stretch")


# ---------------------------------------------------------------------------
# Onglet 2 - Comptes bancaires
# ---------------------------------------------------------------------------

with tabs[1]:
    st.subheader("Comptes bancaires")

    segs = sorted(comptes["segment_client"].dropna().unique())
    seg_sel = st.selectbox("Segment client", segs, index=segs.index("Particulier") if "Particulier" in segs else 0)

    cc = comptes[
        (comptes["segment_client"] == seg_sel)
        & (comptes["type_produit"] == "Compte courant")
    ].copy()

    def to_usd(m, d):
        if pd.isna(m):
            return None
        if d == "CDF":
            return m / cfg.USD_TO_CDF
        if d in (None, "USD"):
            return m
        return None

    cc["depot_min_usd"] = cc.apply(lambda r: to_usd(r["depot_min_montant"], r["depot_min_devise"]), axis=1)
    cc["frais_tenue_usd"] = cc.apply(lambda r: to_usd(r["frais_tenue_montant"], r["frais_tenue_devise"]), axis=1)
    cc["cout_annee_1_usd"] = cc["depot_min_usd"].fillna(0) + cc["frais_tenue_usd"].fillna(0) * 12

    st.markdown(
        f"##### Compte courant le moins cher — segment *{seg_sel}* "
        "(dépôt minimum + 12 mois de frais de tenue, converti en USD)"
    )
    # Une banque peut proposer plusieurs variantes de "Compte courant" (ex: Equity BCDC
    # a Courant Libanga à 1$ ET Compte Diaspora à 200$) : on ne garde que l'offre la
    # moins chère de CHAQUE banque avant de comparer les banques entre elles, sinon
    # une même banque peut apparaître à la fois "moins chère" et "plus chère".
    ranked_all = cc.dropna(subset=["cout_annee_1_usd"]).sort_values("cout_annee_1_usd")
    ranked = ranked_all.drop_duplicates(subset="banque", keep="first")
    if ranked.empty:
        st.info("Pas assez de données chiffrées pour ce segment.")
    else:
        cheapest = ranked.iloc[0]
        priciest = ranked.iloc[-1]
        c1, c2, c3 = st.columns(3)
        c1.metric("Moins cher", cheapest["banque"], f"{cheapest['cout_annee_1_usd']:.2f} $ /an")
        c2.metric("Plus cher", priciest["banque"], f"{priciest['cout_annee_1_usd']:.2f} $ /an")
        c3.metric("Écart 1ère année", f"{priciest['cout_annee_1_usd'] - cheapest['cout_annee_1_usd']:.2f} $")
        st.caption("Pour chaque banque, seule son offre \"Compte courant\" la moins chère est retenue ici.")

        fig = px.bar(
            ranked, x="banque", y="cout_annee_1_usd", color="banque",
            color_discrete_sequence=PALETTE,
            labels={"cout_annee_1_usd": "Coût estimé 1ère année (USD)", "banque": "Banque"},
            hover_data=["depot_min_montant", "depot_min_devise", "frais_tenue_montant", "frais_tenue_devise"],
        )
        fig.update_layout(showlegend=False, xaxis_tickangle=-40, height=440)
        st.plotly_chart(fig, width="stretch")

    st.markdown("##### Banques les plus accessibles (dépôt minimum le plus bas, tous types de comptes)")
    acc = comptes[comptes["segment_client"] == seg_sel].copy()
    acc["depot_min_usd"] = acc.apply(lambda r: to_usd(r["depot_min_montant"], r["depot_min_devise"]), axis=1)
    acc_ranked = (
        acc.dropna(subset=["depot_min_usd"])
        .sort_values("depot_min_usd")
        .drop_duplicates(subset=["banque"])
        [["banque", "type_produit", "depot_min_montant", "depot_min_devise", "depot_min_usd", "depot_min_statut"]]
        .head(10)
    )
    st.dataframe(acc_ranked, width="stretch", hide_index=True)

    st.markdown("##### Détail des comptes — segment sélectionné")
    detail_cols = [
        "banque", "type_produit", "depot_min_montant", "depot_min_devise", "depot_min_statut",
        "frais_tenue_montant", "frais_tenue_devise", "taux_interet_min", "taux_interet_max",
        "depot_min_devise_ambigue",
    ]
    st.dataframe(
        comptes[comptes["segment_client"] == seg_sel][detail_cols].sort_values("banque"),
        width="stretch", hide_index=True,
    )

    st.markdown("##### Écart de coût 1ère année par segment")
    all_seg_costs = []
    for s in segs:
        sub = comptes[(comptes["segment_client"] == s) & (comptes["type_produit"] == "Compte courant")].copy()
        sub["depot_min_usd"] = sub.apply(lambda r: to_usd(r["depot_min_montant"], r["depot_min_devise"]), axis=1)
        sub["frais_tenue_usd"] = sub.apply(lambda r: to_usd(r["frais_tenue_montant"], r["frais_tenue_devise"]), axis=1)
        sub["cout_annee_1_usd"] = sub["depot_min_usd"].fillna(0) + sub["frais_tenue_usd"].fillna(0) * 12
        sub = sub.dropna(subset=["cout_annee_1_usd"])
        if len(sub) >= 2:
            all_seg_costs.append(dict(
                segment=s, min_cout=sub["cout_annee_1_usd"].min(), max_cout=sub["cout_annee_1_usd"].max(),
                ecart=sub["cout_annee_1_usd"].max() - sub["cout_annee_1_usd"].min(),
            ))
    if all_seg_costs:
        seg_df = pd.DataFrame(all_seg_costs)
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(name="Moins cher", x=seg_df["segment"], y=seg_df["min_cout"], marker_color=PALETTE[2]))
        fig3.add_trace(go.Bar(name="Plus cher", x=seg_df["segment"], y=seg_df["max_cout"], marker_color=PALETTE[3]))
        fig3.update_layout(barmode="group", yaxis_title="Coût estimé 1ère année (USD)", height=400)
        st.plotly_chart(fig3, width="stretch")


# ---------------------------------------------------------------------------
# Onglet 3 - Cartes bancaires
# ---------------------------------------------------------------------------

with tabs[2]:
    st.subheader("Cartes bancaires")

    origines = sorted(cartes["origine"].dropna().unique())
    origine_sel = st.multiselect("Origine", origines, default=[o for o in origines if "International" in o])
    types_carte = sorted(cartes["type_carte"].dropna().unique())
    type_sel = st.multiselect("Type", types_carte, default=[t for t in types_carte if "Débit" in t or "Debit" in t])

    cf = cartes.copy()
    if origine_sel:
        cf = cf[cf["origine"].isin(origine_sel)]
    if type_sel:
        cf = cf[cf["type_carte"].isin(type_sel)]

    def to_usd_card(m, d):
        if pd.isna(m):
            return None
        if d == "CDF":
            return m / cfg.USD_TO_CDF
        if d in (None, "USD"):
            return m
        return None

    cf["prix_usd"] = cf.apply(lambda r: to_usd_card(r["prix_montant"], r["prix_devise"]), axis=1)

    st.markdown("##### Carte la moins chère à l'achat (profil filtré ci-dessus)")
    ranked = cf.dropna(subset=["prix_usd"]).sort_values("prix_usd")
    st.dataframe(
        ranked[["banque", "nom_carte", "origine", "type_carte", "prix_montant", "prix_devise", "prix_usd",
                "frais_atm_pct_min", "frais_atm_pct_max", "frais_atm_montant_fixe"]].head(15),
        width="stretch", hide_index=True,
    )

    st.markdown("##### Rapport prix carte / frais de retrait ATM (frais fixes uniquement, comparable)")
    ratio_df = cf.dropna(subset=["prix_usd", "frais_atm_montant_fixe"]).copy()
    if not ratio_df.empty:
        ratio_df["ratio_prix_sur_frais_atm"] = ratio_df["prix_usd"] / ratio_df["frais_atm_montant_fixe"].replace(0, pd.NA)
        fig = px.bar(
            ratio_df.sort_values("ratio_prix_sur_frais_atm"),
            x="nom_carte", y="ratio_prix_sur_frais_atm", color="banque",
            color_discrete_sequence=PALETTE,
            hover_data=["banque", "prix_usd", "frais_atm_montant_fixe"],
        )
        fig.update_layout(xaxis_tickangle=-40, height=420)
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Pas assez de cartes avec un frais ATM fixe (montant en $/CDF) dans le filtre actuel — "
                "beaucoup de banques expriment ce frais en % du montant retiré (voir tableau détaillé plus bas).")

    st.markdown("##### Cartes locales gratuites")
    free_local = cartes[(cartes["origine"] == "Locale") & (cartes["prix_statut"] == "gratuit")]
    if free_local.empty:
        st.info("Aucune carte locale gratuite identifiée dans les données.")
    else:
        st.dataframe(
            free_local[["banque", "nom_carte", "type_carte", "compte_lie"]],
            width="stretch", hide_index=True,
        )

    st.markdown("##### Détail complet des frais de retrait ATM")
    st.dataframe(
        cartes[["banque", "nom_carte", "origine", "frais_atm_pct_min", "frais_atm_pct_max",
                "frais_atm_montant_fixe", "frais_atm_devise_fixe", "frais_atm_raw"]],
        width="stretch", hide_index=True,
    )


# ---------------------------------------------------------------------------
# Onglet 4 - Crédits
# ---------------------------------------------------------------------------

with tabs[3]:
    st.subheader("Crédits particuliers & entreprises")

    sub_tab_pp, sub_tab_pm = st.tabs(["Particuliers", "Entreprises / PME"])

    with sub_tab_pp:
        st.markdown("##### Taux moyen par type de crédit (particuliers)")
        agg = (
            credits_pp.dropna(subset=["taux_min", "taux_max"])
            .groupby("credit_type")
            .agg(taux_min_moyen=("taux_min", "mean"), taux_max_moyen=("taux_max", "mean"),
                 nb_banques=("banque", "nunique"))
            .reset_index()
            .sort_values("taux_min_moyen")
        )
        fig = go.Figure()
        fig.add_trace(go.Bar(name="Taux min moyen", x=agg["credit_type"], y=agg["taux_min_moyen"], marker_color=PALETTE[0]))
        fig.add_trace(go.Bar(name="Taux max moyen", x=agg["credit_type"], y=agg["taux_max_moyen"], marker_color=PALETTE[1]))
        fig.update_layout(barmode="group", xaxis_tickangle=-40, height=460,
                           yaxis_title="Taux d'intérêt moyen (%)")
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "⚠️ Les taux sont exprimés dans des périodicités différentes selon les banques "
            "(mensuel vs annuel) — voir la colonne `taux_periode` dans le détail avant de comparer "
            "deux banques précises."
        )

        st.markdown("##### Comparateur : écart entre banques pour un type de crédit donné")
        ct_sel = st.selectbox("Type de crédit", sorted(credits_pp["credit_type"].dropna().unique()))
        detail = credits_pp[credits_pp["credit_type"] == ct_sel].dropna(subset=["taux_min"]).sort_values("taux_min")
        st.dataframe(
            detail[["banque", "taux_min", "taux_max", "taux_periode", "montant_min", "montant_max",
                    "montant_devise", "duree_raw", "conditions_raw"]],
            width="stretch", hide_index=True,
        )

    with sub_tab_pm:
        st.markdown("##### Activité par banque sur le financement PME/entreprise")
        act = credits_pm.groupby("banque").agg(
            nb_produits=("credit_type", "count"),
            taux_min_moyen=("taux_min", "mean"),
            taux_max_moyen=("taux_max", "mean"),
        ).reset_index().sort_values("nb_produits", ascending=False)
        fig = px.bar(
            act, x="banque", y="nb_produits", color="banque", color_discrete_sequence=PALETTE,
            labels={"nb_produits": "Nombre de produits de crédit entreprise recensés"},
        )
        fig.update_layout(showlegend=False, xaxis_tickangle=-40, height=420)
        st.plotly_chart(fig, width="stretch")

        st.markdown("##### Coût moyen (taux) : crédit d'exploitation vs crédit d'investissement")
        exploit_mask = credits_pm["credit_type"].str.contains(
            "exploitation|caisse|fonds de roulement|trésorerie|treso", case=False, na=False)
        invest_mask = credits_pm["credit_type"].str.contains(
            "investissement|équipement|equipement|actif", case=False, na=False)
        comp = pd.DataFrame({
            "catégorie": ["Exploitation"] * exploit_mask.sum() + ["Investissement"] * invest_mask.sum(),
            "taux_min": pd.concat([credits_pm.loc[exploit_mask, "taux_min"], credits_pm.loc[invest_mask, "taux_min"]]),
        }).dropna()
        if not comp.empty:
            fig2 = px.box(comp, x="catégorie", y="taux_min", color="catégorie", color_discrete_sequence=PALETTE)
            fig2.update_layout(showlegend=False, height=380, yaxis_title="Taux min (%)")
            st.plotly_chart(fig2, width="stretch")

        st.caption(
            "⚠️ EQUITY BCDC, ECOBANK et UBA utilisent leur propre nomenclature de produits "
            "(colonne `taxonomie` = banque_propre) — non alignée sur la taxonomie commune des "
            "8 autres banques. Ne pas comparer directement un 'type de crédit' entre ces 3 banques "
            "et les autres sans relire le libellé exact."
        )
        st.markdown("##### Détail")
        st.dataframe(
            credits_pm[["banque", "credit_type", "taxonomie", "taux_min", "taux_max", "montant_min",
                        "montant_max", "montant_devise", "duree_raw", "taux_suspect"]].sort_values("banque"),
            width="stretch", hide_index=True,
        )


# ---------------------------------------------------------------------------
# Onglet 5 - Épargne & placement
# ---------------------------------------------------------------------------

with tabs[4]:
    st.subheader("Épargne & placement (dépôts à terme)")

    devises = sorted(placement["taux_devise"].dropna().unique())
    dev_sel = st.selectbox("Devise", devises, index=devises.index("USD") if "USD" in devises else 0)

    pf = placement[placement["taux_devise"] == dev_sel].dropna(subset=["taux_max"]).sort_values("taux_max", ascending=False)
    st.markdown(f"##### Meilleur rendement DAT en {dev_sel} (taux max annoncé)")
    fig = px.bar(
        pf, x="banque", y="taux_max", color="banque", color_discrete_sequence=PALETTE,
        hover_data=["taux_min", "depot_min_montant", "depot_min_devise", "duree_raw"],
        labels={"taux_max": "Taux max (%)"},
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-40, height=440)
    st.plotly_chart(fig, width="stretch")

    st.dataframe(
        pf[["banque", "type_produit", "taux_min", "taux_max", "depot_min_montant", "depot_min_devise",
            "duree_raw", "conditions_raw"]],
        width="stretch", hide_index=True,
    )
    st.caption(
        "Certaines banques indexent leur taux par tranche de montant/durée (ex. Sofibanque) — "
        "le taux max affiché correspond à la tranche la plus favorable annoncée, à confirmer "
        "auprès de la banque pour un montant/durée précis (voir `conditions_raw`)."
    )

    st.markdown("##### Packs (offres groupées) — coût mensuel par banque")
    if not packs.empty:
        pk = packs.dropna(subset=["cout_mensuel_montant"]).sort_values(["banque", "cout_mensuel_montant"])
        fig2 = px.bar(
            pk, x="nom_pack", y="cout_mensuel_montant", color="banque", color_discrete_sequence=PALETTE,
            labels={"cout_mensuel_montant": "Coût mensuel (USD)"},
        )
        fig2.update_layout(xaxis_tickangle=-40, height=420)
        st.plotly_chart(fig2, width="stretch")
        st.dataframe(
            packs[["banque", "nom_pack", "cible", "cout_mensuel_montant", "produits", "cartes", "credits", "avantages"]],
            width="stretch", hide_index=True,
        )
    else:
        st.info("Pas de données Packs disponibles.")


# ---------------------------------------------------------------------------
# Onglet 6 - Digital & réseau
# ---------------------------------------------------------------------------

with tabs[5]:
    st.subheader("Digital & réseau d'agences/DAB")

    st.markdown("##### Offre digitale la plus complète")
    dig = portefeuille.sort_values("nb_canaux_digitaux", ascending=False)
    fig = px.bar(
        dig, x="banque", y="nb_canaux_digitaux", color="banque", color_discrete_sequence=PALETTE,
        labels={"nb_canaux_digitaux": "Nombre de canaux digitaux disponibles (sur 6)"},
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-40, height=420)
    st.plotly_chart(fig, width="stretch")
    canal_cols = [c for c in portefeuille.columns if c.endswith("_dispo")]
    st.dataframe(
        portefeuille[["banque", "nb_canaux_digitaux"] + canal_cols],
        width="stretch", hide_index=True,
    )

    st.markdown("##### Densité de DAB par province")
    prov = atms.groupby("province").size().reset_index(name="nb_dab").sort_values("nb_dab", ascending=False)
    fig2 = px.bar(
        prov, x="province", y="nb_dab", color="nb_dab", color_continuous_scale="Teal",
        labels={"nb_dab": "Nombre de DAB recensés", "province": "Province"},
    )
    fig2.update_layout(xaxis_tickangle=-40, height=440, coloraxis_showscale=False)
    st.plotly_chart(fig2, width="stretch")
    st.caption(
        "Zones potentiellement sous-desservies : provinces avec très peu de DAB recensés "
        "par rapport à leur population (à croiser avec des données démographiques externes "
        "non incluses dans ce fichier)."
    )

    st.markdown("##### Couverture géographique DAB par banque")
    cov = atms.groupby("banque").agg(
        nb_dab=("reference", "count"), nb_provinces=("province", "nunique"), nb_villes=("ville", "nunique"),
    ).reset_index().sort_values("nb_provinces", ascending=False)
    fig3 = px.bar(
        cov, x="banque", y="nb_provinces", color="banque", color_discrete_sequence=PALETTE,
        hover_data=["nb_dab", "nb_villes"],
        labels={"nb_provinces": "Nombre de provinces couvertes"},
    )
    fig3.update_layout(showlegend=False, xaxis_tickangle=-40, height=420)
    st.plotly_chart(fig3, width="stretch")
    st.dataframe(cov, width="stretch", hide_index=True)

    st.markdown("##### Carte des DAB par ville (filtrable par banque)")
    banque_dab_sel = st.multiselect("Filtrer par banque", sorted(atms["banque"].dropna().unique()))
    atms_f = atms[atms["banque"].isin(banque_dab_sel)] if banque_dab_sel else atms
    ville_counts = atms_f.groupby(["province", "ville"]).size().reset_index(name="nb_dab").sort_values("nb_dab", ascending=False)
    st.dataframe(ville_counts.head(30), width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Onglet 7 - Vision transversale
# ---------------------------------------------------------------------------

with tabs[6]:
    st.subheader("Vision transversale")

    st.markdown("##### Banques les plus complètes (tous produits confondus)")
    completude = consolide.groupby("banque")["categorie"].nunique().reset_index(name="nb_categories")
    completude = completude.sort_values("nb_categories", ascending=False)
    fig = px.bar(
        completude, x="banque", y="nb_categories", color="banque", color_discrete_sequence=PALETTE,
        labels={"nb_categories": "Nombre de catégories de produits couvertes (sur 6)"},
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-40, height=420)
    st.plotly_chart(fig, width="stretch")

    st.markdown("##### Niches sous-exploitées (produits absents chez la majorité des banques)")
    niche = (
        consolide.groupby(["categorie", "sous_type"])["banque"].nunique()
        .reset_index(name="nb_banques")
        .sort_values("nb_banques")
    )
    niche = niche[niche["nb_banques"] <= max(2, len(ALL_BANKS) // 4)]
    st.dataframe(niche.head(30), width="stretch", hide_index=True)
    st.caption(
        "Produits proposés par 2 banques ou moins (ou par ≤25% du panel) — pistes de "
        "différenciation ou de demande potentiellement non couverte."
    )

    st.markdown("##### Profil le plus économique par type de client")
    profil_sel = st.selectbox(
        "Profil client",
        ["Jeune salarié (particulier, entrée de gamme)", "PME naissante", "ONG"],
    )
    if profil_sel.startswith("Jeune"):
        prof_df = comptes[(comptes["segment_client"] == "Particulier") & (comptes["type_produit"] == "Compte courant")]
    elif profil_sel == "PME naissante":
        prof_df = comptes[comptes["segment_client"] == "PME/Société"]
    else:
        prof_df = comptes[comptes["segment_client"] == "ONG"]

    prof_df = prof_df.copy()
    prof_df["depot_min_usd"] = prof_df.apply(
        lambda r: (r["depot_min_montant"] / cfg.USD_TO_CDF) if r["depot_min_devise"] == "CDF"
        else r["depot_min_montant"], axis=1,
    )
    ranked_profil = prof_df.dropna(subset=["depot_min_usd"]).sort_values("depot_min_usd").head(10)
    st.dataframe(
        ranked_profil[["banque", "type_produit", "depot_min_montant", "depot_min_devise",
                        "frais_tenue_montant", "frais_tenue_devise"]],
        width="stretch", hide_index=True,
    )


# ---------------------------------------------------------------------------
# Onglet 8 - Données à vérifier
# ---------------------------------------------------------------------------

with tabs[7]:
    st.subheader("Cas ambigus détectés par le parsing")
    st.markdown(
        "Ces lignes n'ont **pas** été devinées automatiquement (devise incertaine, "
        "taux qui pourrait ne pas en être un, segment atypique...). À relire avant de "
        "faire confiance à un classement qui les inclut."
    )
    if flags.empty:
        st.success("Aucun cas ambigu signalé.")
    else:
        raison_sel = st.multiselect("Filtrer par raison", sorted(flags["raison"].unique()))
        ff = flags[flags["raison"].isin(raison_sel)] if raison_sel else flags
        st.dataframe(ff, width="stretch", hide_index=True)
        st.caption(f"{len(ff)} ligne(s) affichée(s) sur {len(flags)} au total.")
