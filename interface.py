import calendar
from datetime import datetime, timedelta, date
from typing import Optional, Dict, Any, Tuple, List
import inspect
import io

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import streamlit as st
import numpy as np

# Importations des modules du projet (avec l'ajout de supprimer_donnees_par_call_type_et_annee)[cite: 5]
from app.core.erlang_math import calculate_staffing_project
from app.core.database import (
    sauvegarder_configuration, 
    modifier_configuration,
    supprimer_configuration,
    supprimer_donnees_par_call_type_et_annee,
    sauvegarder_profil_excel, 
    recuperer_configurations_enregistrees, 
    charger_donnees_simulation,
    verifier_authentification
)
from app.utils.calendar_utils import MONTH_NAMES, WEEKDAY_NAMES, YEAR_CHOICES
from app.utils.data_utils import (
    expand_distribution_file,
    fill_missing_with_global_defaults,
    find_hourly_volume_column,
    load_input_dataframe,
    normalize_column_names,
    normalize_number,
    normalize_weight,
    parse_datetime,
    validate_required_columns,
    validate_row_values,
    filter_operating_hours,
)

VOLUME_ANNUEL_PAR_DEFAUT = 500_000
POIDS_MOIS_PAR_DEFAUT = 0.0973
POIDS_HEURE_PAR_DEFAUT = 0.0183047
JOURS_Dans_MOIS_PAR_DEFAUT = 30
HEURE_DEBUT_SERVICE = 6
HEURE_FIN_SERVICE = 21

CLES_ETAT_SESSION = [
    "df_entree",
    "df_entree_auto",
    "df_valide",
    "df_resultats",
    "df_final",
    "mappage_infere",
    "colonne_horaire_cachee",
    "annee_calendrier_entree",
    "simulation_lancee",
]


def executer_fonction_utilitaire_securisee(fonction: Any, df: pd.DataFrame, annee: int) -> Any:
    try:
        signature = inspect.signature(fonction)
        if len(signature.parameters) >= 2 or any(cle in signature.parameters for cle in ["year", "calendar_year", "selected_year"]):
            return fonction(df, annee)
        return fonction(df)
    except Exception:
        try:
            return fonction(df, annee)
        except TypeError:
            return fonction(df)


@st.cache_data(show_spinner=False)
def charger_dataframe_entree_cache(fichier_charge: Any, annee_calendrier: int) -> pd.DataFrame:
    return executer_fonction_utilitaire_securisee(load_input_dataframe, fichier_charge, annee_calendrier)


def réinitialiser_etat_chargement() -> None:
    for cle in CLES_ETAT_SESSION:
        st.session_state.pop(cle, None)
    st.session_state.pop("historique_agents_rotation", None)


def initialiser_etat_session() -> None:
    annee_actuelle = str(datetime.now().year)
    valeurs_par_defaut = {
        "connecte": False,
        "user_info": None,
        "nom_fichier_charge": None,
        "df_entree": None,
        "df_entree_auto": None,
        "df_valide": None,
        "df_resultats": None,
        "df_final": None,
        "mappage_infere": None,
        "colonne_horaire_cachee": None,
        "annee_calendrier_entree": None,
        "annee_selectionnee": "2026",
        "mois_selectionne": "Tous les mois",
        "jour_selectionne": "Tous les jours",
        "heure_selectionnee": "Toutes les heures",
        "afficher_selecteur_annee": True,
        "afficher_selecteur_mois": True,
        "afficher_selecteur_jour": True,
        "afficher_selecteur_heure": True,
        "simulation_lancee": False,
    }
    for cle, valeur in valeurs_par_defaut.items():
        st.session_state.setdefault(cle, valeur)
    if st.session_state["annee_selectionnee"] == "Toutes les années":
        st.session_state["annee_selectionnee"] = annee_actuelle


def creer_bouton_export_excel(df: pd.DataFrame, nom_fichier: str, cle_unique: str) -> None:
    output = io.BytesIO()
    df_export = df.copy()

    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_export.to_excel(writer, index=False, sheet_name='Donnees')
        
        worksheet = writer.sheets['Donnees']
        
        from openpyxl.styles import Alignment
        for row in worksheet.iter_rows(min_row=1, max_row=worksheet.max_row, min_col=1, max_col=worksheet.max_column):
            for cell in row:
                if cell.row == 1:
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        for col in worksheet.columns:
            max_length = 0
            col_letter = col[0].column_letter
            for cell in col:
                try:
                    if cell.value:
                        lines = str(cell.value).split('\n')
                        for line in lines:
                            if len(line) > max_length:
                                max_length = len(line)
                except:
                    pass
            adjusted_width = max(max_length + 4, 35) if col_letter != 'A' else max(max_length + 4, 22)
            worksheet.column_dimensions[col_letter].width = adjusted_width

    excel_data = output.getvalue()
    
    st.download_button(
        label="📥 Exporter en Excel (Format Étendu & Clair)",
        data=excel_data,
        file_name=nom_fichier,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=cle_unique
    )


def afficher_page_connexion() -> None:
    st.title("🔐 Connexion - Application WFM Erlang-C")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("Veuillez vous identifier pour accéder à l'outil de planification.")
        
        with st.form("form_connexion"):
            username = st.text_input("Nom d'utilisateur")
            password = st.text_input("Mot de passe", type="password")
            submit_btn = st.form_submit_button("Se connecter", type="primary", use_container_width=True)
            
            if submit_btn:
                if not username or not password:
                    st.warning("Veuillez remplir tous les champs.")
                else:
                    resultat = verifier_authentification(username, password)
                    if resultat.get("succes"):
                        st.session_state["connecte"] = True
                        st.session_state["user_info"] = resultat.get("user")
                        st.success("Connexion réussie !")
                        st.rerun()
                    else:
                        st.error(resultat.get("message", "Erreur d'authentification."))


def construire_cadre_horaire(df_valide: pd.DataFrame) -> pd.DataFrame:
    if "Datetime" not in df_valide.columns:
        return df_valide

    valeurs_minutes = sorted(df_valide["Datetime"].dt.minute.dropna().unique())
    if all(minute == 0 for minute in valeurs_minutes):
        return df_valide

    colonne_horaire = "Volume_Heure" if "Volume_Heure" in df_valide.columns else find_hourly_volume_column(df_valide)
    if colonne_horaire is None:
        return df_valide

    df = df_valide.copy()
    df["Hour"] = df["Datetime"].dt.floor("H")
    colonnes_agregation = {colonne_horaire: "sum"}
    if "AHT" in df.columns:
        def dmt_ponderee(groupe: pd.DataFrame) -> float:
            poids = pd.to_numeric(groupe[colonne_horaire], errors="coerce").fillna(0)
            valeurs = pd.to_numeric(groupe["AHT"], errors="coerce").fillna(0)
            poids_total = poids.sum()
            if poids_total <= 0:
                return valeurs.mean() if len(valeurs) else 0
            return (poids * valeurs).sum() / poids_total

        colonnes_agregation["AHT"] = dmt_ponderee

    if "Volume_Annuel" in df.columns:
        colonnes_agregation["Volume_Annuel"] = "first"
    if "Poids_Mois" in df.columns:
        colonnes_agregation["Poids_Mois"] = "first"
    if "Poids_Jour" in df.columns:
        colonnes_agregation["Poids_Jour"] = "first"
    if "Poids_Heure" in df.columns:
        colonnes_agregation["Poids_Heure"] = "first"
    if "Jours_Dans_Mois" in df.columns:
        colonnes_agregation["Jours_Dans_Mois"] = "first"

    groupe = df.groupby("Hour").agg(colonnes_agregation).reset_index()
    groupe = groupe.rename(columns={"Hour": "Datetime", colonne_horaire: "Volume_Heure"})
    groupe["Datetime"] = pd.to_datetime(groupe["Datetime"])
    if "AHT" in groupe.columns:
        groupe["AHT"] = groupe["AHT"].astype(float)
    return groupe


def creer_selectbox_mappage(
    champ: str,
    en_tetes_bruts: List[str],
    mappage_infere: Dict[str, str],
    optionnel: bool = False
) -> None:
    valeur_par_defaut = ""
    for source, cible in mappage_infere.items():
        if cible == champ:
            valeur_par_defaut = source
            break
    options = [""] + en_tetes_bruts
    index_defaut = options.index(valeur_par_defaut) if valeur_par_defaut in options else 0
    libelle = champ + " (optionnel)" if optionnel else champ
    st.selectbox(libelle, options, index=index_defaut, key=f"mappage_{champ}")


def construire_tables_resultats(
    df: pd.DataFrame,
    dmt_defaut: float,
    cible_qos: float,
    temps_qos: int,
    occupation: float,
    absenteisme: float,
    conges: float,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    df = df.copy()
    if "Datetime" in df.columns:
        df = df.sort_values(by="Datetime").reset_index(drop=True)

    colonne_horaire = "Volume_Heure" if "Volume_Heure" in df.columns else None

    volumes_calcules = []
    trafics_calcules = []
    qos_obtenus = []
    etp_en_ligne = []
    agents_bruts = []
    jours_mois_list = []

    for _, ligne in df.iterrows():
        val_pm = ligne.get("Poids_Mois")
        if isinstance(val_pm, pd.Series):
            val_pm = val_pm.iloc[0] if not val_pm.empty else None
        poids_mois = normalize_weight(val_pm)
        if poids_mois is None or poids_mois == 0:
            poids_mois = POIDS_MOIS_PAR_DEFAUT

        val_pj = ligne.get("Poids_Jour")
        if isinstance(val_pj, pd.Series):
            val_pj = val_pj.iloc[0] if not val_pj.empty else None
        poids_jour = normalize_weight(val_pj)
        if poids_jour is None:
            raise ValueError(f"Erreur critique : Aucun poids journalier rattaché pour la date {ligne.get('Datetime')}.")

        val_ph = ligne.get("Poids_Heure")
        if isinstance(val_ph, pd.Series):
            val_ph = val_ph.iloc[0] if not val_ph.empty else None
        poids_heure = normalize_weight(val_ph)
        if poids_heure is None or poids_heure == 0:
            poids_heure = POIDS_HEURE_PAR_DEFAUT

        val_jm = ligne.get("Jours_Dans_Mois")
        if isinstance(val_jm, pd.Series):
            val_jm = val_jm.iloc[0] if not val_jm.empty else None
        
        jours_dans_mois = normalize_number(val_jm)
        if jours_dans_mois is None or jours_dans_mois <= 0:
            if "Datetime" in df.columns and pd.notna(ligne.get("Datetime")):
                date_analyse = ligne.get("Datetime")
                if isinstance(date_analyse, pd.Series):
                    date_analyse = date_analyse.iloc[0]
                date_analyse = pd.to_datetime(date_analyse)
                jours_dans_mois = float(calendar.monthrange(int(date_analyse.year), int(date_analyse.month))[1])
            else:
                jours_dans_mois = float(JOURS_Dans_MOIS_PAR_DEFAUT)

        jours_mois_list.append(jours_dans_mois)
        semaines_dans_mois = jours_dans_mois / 7.0

        val_aht = ligne.get("AHT")
        if isinstance(val_aht, pd.Series):
            val_aht = val_aht.iloc[0] if not val_aht.empty else None
        dmt_finale = normalize_number(val_aht)
        if dmt_finale is None or dmt_finale <= 0:
            dmt_finale = dmt_defaut

        val_va = ligne.get("Volume_Annuel")
        if isinstance(val_va, pd.Series):
            val_va = val_va.iloc[0] if not val_va.empty else None
        volume_annuel = normalize_number(val_va)
        if volume_annuel is None or volume_annuel <= 0:
            volume_annuel = VOLUME_ANNUEL_PAR_DEFAUT

        volume_heure_override = None
        if colonne_horaire and pd.notna(ligne.get(colonne_horaire)):
            val_vh = ligne.get(colonne_horaire)
            if isinstance(val_vh, pd.Series):
                val_vh = val_vh.iloc[0] if not val_vh.empty else None
            valeur = normalize_number(val_vh)
            if valeur is not None and valeur > 0:
                volume_heure_override = valeur

        if volume_heure_override is None:
            volume_mensuel = volume_annuel * poids_mois
            volume_hebdomadaire = volume_mensuel / semaines_dans_mois
            volume_journalier = volume_hebdomadaire * poids_jour
            volume_horaire_calcule = volume_journalier * poids_heure
        else:
            volume_horaire_calcule = volume_heure_override

        resultat = calculate_staffing_project(
            volume_annuel=volume_annuel,
            poids_mois=poids_mois,
            poids_jour=poids_jour,
            poids_heure=poids_heure,
            days_in_month=jours_dans_mois,
            aht=dmt_finale,
            target_sl=cible_qos,
            target_time=temps_qos,
            occupation=occupation,
            absenteeism=absenteisme,
            vacations=conges,
            volume_heure_override=volume_horaire_calcule,
        )

        volumes_calcules.append(volume_horaire_calcule)
        trafics_calcules.append(resultat.get("Traffic_Erlangs", 0.0))
        qos_obtenus.append(resultat.get("SLA_Obtenu", 0.0))
        etp_en_ligne.append(resultat.get("Agents_En_Ligne", 0.0))
        agents_bruts.append(resultat.get("NB_A_Planifier", 0.0))

    df["Volume_Calcule"] = volumes_calcules
    df["Traffic_Erlangs"] = trafics_calcules
    df["SLA_Obtenu"] = qos_obtenus
    df["ETP_En_Ligne"] = etp_en_ligne
    df["NB_Agents_Bruts"] = agents_bruts
    df["Jours_Dans_Mois"] = jours_mois_list
    df["AHT_Applique"] = df["AHT"].fillna(dmt_defaut) if "AHT" in df.columns else dmt_defaut

    colonnes_a_converse = [
        "Datetime", "Volume_Calcule", "Traffic_Erlangs", "SLA_Obtenu",
        "ETP_En_Ligne", "NB_Agents_Bruts",
        "AHT_Applique", "Volume_Annuel", "Poids_Mois", "Poids_Jour",
        "Poids_Heure", "Jours_Dans_Mois"
    ]
    df_resultats = df[[col for col in colonnes_a_converse if col in df.columns]].copy()

    df_final = df_resultats.copy()
    df_final["Mois_Seul"] = df_final["Datetime"].dt.month.apply(lambda m: MONTH_NAMES[m - 1])
    df_final["Jour_Nom"] = df_final["Datetime"].dt.dayofweek.map(WEEKDAY_NAMES)
    return df_resultats, df_final


def generer_planning_continu(
    df_filtre: pd.DataFrame, 
    heure_debut: int = 6, 
    heure_fin: int = 21,
    marge_securite: float = 1.0
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    df_filtre = df_filtre.copy()
    df_filtre["Datetime"] = pd.to_datetime(df_filtre["Datetime"])
    dates_selectionnees = sorted(df_filtre["Datetime"].dt.date.unique())
    
    if not dates_selectionnees:
        return pd.DataFrame(), pd.DataFrame()
    
    annee_reference = dates_selectionnees[0].year
    date_ancrage_absolu = date(annee_reference, 1, 1)
    
    heures_ouverture = list(range(heure_debut, heure_fin + 1))
    nombre_heures = len(heures_ouverture)
    
    besoins_matrice = {d: np.zeros(nombre_heures) for d in dates_selectionnees}
    pics_journaliers = {}
    
    for d in dates_selectionnees:
        df_d = df_filtre[df_filtre["Datetime"].dt.date == d]
        for _, ligne in df_d.iterrows():
            h = ligne["Datetime"].hour
            if heure_debut <= h <= heure_fin:
                idx_h = h - heure_debut
                besoin_val = ligne.get("NB_Agents_Bruts", ligne.get("Besoin_Agents", 2))
                besoins_matrice[d][idx_h] = int(np.ceil(besoin_val))
        pics_journaliers[d] = int(np.max(besoins_matrice[d]))

    pic_max_global = max(pics_journaliers.values(), default=1)
    total_agents_necessaires = int(np.ceil(pic_max_global * 7 / 5))
    agents = [f"Agent_{i:02d}" for i in range(1, total_agents_necessaires + 1)]
    
    shifts_definitions = {
        "Shift Matin": {"debut_str": "06:00", "libelle": "06:00 - 16:23"},
        "Shift Journée": {"debut_str": "08:00", "libelle": "08:00 - 18:23"},
        "Shift Soir": {"debut_str": "10:37", "libelle": "10:37 - 21:00"}
    }

    planning_final = {agent: {d: "OFF" for d in dates_selectionnees} for agent in agents}
    pauses_agents = {agent: {d: "Repos" for d in dates_selectionnees} for agent in agents}

    for d in dates_selectionnees:
        jours_ecoules = (d - date_ancrage_absolu).days
        besoin_du_jour = besoins_matrice[d]
        
        actifs_du_jour = []
        for idx_agent, agent in enumerate(agents):
            offset_agent = (idx_agent * 2) % 7
            if ((jours_ecoules + offset_agent) % 7) < 5:
                actifs_du_jour.append(agent)
        
        nb_actifs = len(actifs_du_jour)
        if nb_actifs == 0:
            continue

        best_alloc = (0, 0, nb_actifs)
        meilleur_score = float("inf")
        
        for s_matin in range(0, nb_actifs + 1):
            for s_journee in range(0, nb_actifs - s_matin + 1):
                s_soir = nb_actifs - s_matin - s_journee
                
                couverture = np.zeros(nombre_heures)
                couverture[0:10] += s_matin
                couverture[2:12] += s_journee
                couverture[4] += s_soir * 0.38
                couverture[5:15] += s_soir
                
                deficits = np.maximum(0, besoin_du_jour - couverture)
                surplus = np.maximum(0, couverture - besoin_du_jour)
                score = (np.sum(deficits) * 1000) + np.sum(surplus)
                
                if score < meilleur_score:
                    meilleur_score = score
                    best_alloc = (s_matin, s_journee, s_soir)

        s_m, s_j, s_s = best_alloc
        
        groupes = {
            "Shift Matin": actifs_du_jour[0:s_m],
            "Shift Journée": actifs_du_jour[s_m:s_m + s_j],
            "Shift Soir": actifs_du_jour[s_m + s_j:]
        }

        for nom_shift, list_ag in groupes.items():
            debut_str = shifts_definitions[nom_shift]["debut_str"]
            libelle_shift = shifts_definitions[nom_shift]["libelle"]
            dt_debut = datetime.strptime(debut_str, "%H:%M")

            if nom_shift == "Shift Matin":
                p1_base = dt_debut + timedelta(hours=2)
                dej_base = dt_debut + timedelta(hours=5, minutes=30)
                p2_base = dt_debut + timedelta(hours=7, minutes=30)
                p3_base = dt_debut + timedelta(hours=9)
            elif nom_shift == "Shift Journée":
                p1_base = dt_debut + timedelta(hours=2)
                dej_base = dt_debut + timedelta(hours=4, minutes=30)
                p2_base = dt_debut + timedelta(hours=7)
                p3_base = dt_debut + timedelta(hours=9)
            else:
                p1_base = dt_debut + timedelta(hours=2)
                dej_base = dt_debut + timedelta(hours=3, minutes=23)
                p2_base = dt_debut + timedelta(hours=6, minutes=23)
                p3_base = dt_debut + timedelta(hours=8, minutes=53)

            for idx_in_shift, agent in enumerate(list_ag):
                planning_final[agent][d] = libelle_shift
                micro_decalage = timedelta(minutes=(idx_in_shift % 4) * 15)
                
                p1 = p1_base + micro_decalage
                dej = dej_base + micro_decalage
                p2 = p2_base + micro_decalage
                p3 = p3_base + micro_decalage

                pauses_agents[agent][d] = (
                    f"P1 (15m): {p1.strftime('%H:%M')} | "
                    f"Déjeuner (1h): {dej.strftime('%H:%M')} | "
                    f"P2 (10m): {p2.strftime('%H:%M')} | "
                    f"P3 (10m): {p3.strftime('%H:%M')}"
                )

    lignes_planning = []
    for agent in agents:
        jours_travailles = sum(1 for d in dates_selectionnees if planning_final[agent][d] != "OFF")
        ligne = {"Agent": agent, "Total Jours": jours_travailles}
        for d in dates_selectionnees:
            en_tete_col = d.strftime("%a %d/%m")
            ligne[en_tete_col] = planning_final[agent][d]
        lignes_planning.append(ligne)

    lignes_pauses = []
    for agent in agents:
        ligne = {"Agent": agent}
        for d in dates_selectionnees:
            en_tete_col = d.strftime("%a %d/%m")
            val_pause = pauses_agents[agent][d]
            if val_pause != "Repos":
                ligne[en_tete_col] = val_pause
            else:
                ligne[en_tete_col] = "Repos"
        lignes_pauses.append(ligne)

    return pd.DataFrame(lignes_planning), pd.DataFrame(lignes_pauses)


def main() -> None:
    st.set_page_config(page_title="WFM Erlang-C Cascade Project", page_icon="📊", layout="wide")
    initialiser_etat_session()

    if not st.session_state.get("connecte", False):
        afficher_page_connexion()
        return

    user_info = st.session_state.get("user_info", {})
    prenom = user_info.get("first_name", "Utilisateur")
    nom = user_info.get("last_name", "")
    role_label = user_info.get("role_label", "Rôle non défini")
    
    est_admin = role_label.lower() in ["admin", "administrateur"] or user_info.get("is_admin", False)

    st.title("📊 Application de Planification WFM — Modèle Cascade")

    with st.sidebar:
        st.success(f"Connecté : **{prenom} {nom}**\n\n*Rôle : {role_label}*")
        if st.button("🚪 Se déconnecter", use_container_width=True):
            st.session_state["connecte"] = False
            st.session_state["user_info"] = None
            réinitialiser_etat_chargement()
            st.rerun()

        st.markdown("---")
        st.header("⚙️ Paramètres de Simulation")
        
        st.subheader("📂 Charger une config (BDD)")
        configs_db = recuperer_configurations_enregistrees()
        
        if configs_db:
            options_dict = {
                f"Année {c['annee']} - {c['call_type_code']} (ID: {c['config_id']})": c['config_id'] 
                for c in configs_db
            }
            
            choix_db = st.selectbox(
                "Configurations enreg. :", 
                ["-- Choisir une config --"] + list(options_dict.keys()), 
                key="select_config_db"
            )
            
            if st.button("📥 Charger et relancer", key="btn_charger_db"):
                valeur_selectionnee = st.session_state.get("select_config_db", "-- Choisir une config --")
                if valeur_selectionnee != "-- Choisir une config --":
                    config_id_selectionne = options_dict[valeur_selectionnee]
                    
                    try:
                        df_charge_db, params_db = charger_donnees_simulation(config_id_selectionne)
                        
                        if df_charge_db is not None and not df_charge_db.empty:
                            réinitialiser_etat_chargement()
                            st.cache_data.clear()
                            
                            annee_cfg = int(params_db.get("annee", 2026))
                            st.session_state["annee_selectionnee"] = str(annee_cfg)
                            st.session_state["df_entree"] = df_charge_db
                            st.session_state["nom_fichier_charge"] = f"BDD_Config_{config_id_selectionne}"
                            
                            df_entree_auto, mappage_infere = normalize_column_names(df_charge_db)
                            st.session_state["df_entree_auto"] = df_entree_auto
                            st.session_state["mappage_infere"] = mappage_infere
                            
                            date_debut = pd.to_datetime(f"{annee_cfg}-01-01 06:00:00")
                            date_fin = pd.to_datetime(f"{annee_cfg}-12-31 21:00:00")
                            toutes_les_heures = pd.date_range(start=date_debut, end=date_fin, freq="h")
                            
                            df_valide = pd.DataFrame({"Datetime": toutes_les_heures})
                            df_valide["Volume_Annuel"] = float(params_db.get("volume_annuel", VOLUME_ANNUEL_PAR_DEFAUT))
                            
                            dmt_val = float(params_db.get("target_aht", 130))
                            df_valide["AHT"] = dmt_val
                            
                            for col_poids in ["Volume_Annuel", "AHT"]:
                                if col_poids in df_charge_db.columns:
                                    val_serie = df_charge_db[col_poids].dropna()
                                    if not val_serie.empty:
                                        vals = val_serie.values
                                        df_valide[col_poids] = vals[0] if len(vals) == 1 else np.resize(vals, len(df_valide))
                                    else:
                                        df_valide[col_poids] = (
                                            VOLUME_ANNUEL_PAR_DEFAUT if col_poids == "Volume_Annuel" else dmt_val
                                        )
                                else:
                                    df_valide[col_poids] = (
                                        VOLUME_ANNUEL_PAR_DEFAUT if col_poids == "Volume_Annuel" else dmt_val
                                    )

                            df_charge_db.columns = [str(c).strip() for c in df_charge_db.columns]
                            col_poids_mois_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["poids_mois", "poidsmois", "weight_month", "poids_mensuel"]), None)
                            col_mois_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["mois", "month", "mois_annee"]), None)

                            mapping_mois_fr = {
                                1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
                                5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
                                9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre"
                            }

                            if col_mois_trouvee and col_poids_mois_trouvee:
                                df_charge_db["Temp_Mois_Str"] = df_charge_db[col_mois_trouvee].astype(str).str.strip().str.capitalize()
                                mapping_poids_mois = df_charge_db.set_index("Temp_Mois_Str")[col_poids_mois_trouvee].to_dict()

                                df_valide["Temp_Month_Num"] = df_valide["Datetime"].dt.month
                                df_valide["Temp_Mois_Nom"] = df_valide["Temp_Month_Num"].map(mapping_mois_fr)
                                
                                df_valide["Poids_Mois"] = df_valide["Temp_Mois_Nom"].map(mapping_poids_mois)
                                if df_valide["Poids_Mois"].isna().any():
                                    mapping_poids_mois_num = df_charge_db.set_index(col_mois_trouvee)[col_poids_mois_trouvee].to_dict()
                                    df_valide["Poids_Mois"] = df_valide["Poids_Mois"].fillna(df_valide["Temp_Month_Num"].map(mapping_poids_mois_num))

                                df_valide = df_valide.drop(columns=[col for col in ["Temp_Month_Num", "Temp_Mois_Nom"] if col in df_valide.columns])
                            else:
                                df_valide["Poids_Mois"] = POIDS_MOIS_PAR_DEFAUT

                            if "Poids_Mois" not in df_valide.columns or df_valide["Poids_Mois"].isna().any():
                                df_valide["Poids_Mois"] = df_valide["Poids_Mois"].fillna(POIDS_MOIS_PAR_DEFAUT)

                            col_poids_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["poids_jour", "poidsjour", "weight_day"]), None)
                            col_jour_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["jour", "day", "jour_semaine"]), None)

                            mapping_jours_fr = {
                                0: "Lundi", 1: "Mardi", 2: "Mercredi", 3: "Jeudi",
                                4: "Vendredi", 5: "Samedi", 6: "Dimanche"
                            }

                            if col_jour_trouvee and col_poids_trouvee:
                                df_charge_db["Temp_Jour_Nom"] = df_charge_db[col_jour_trouvee].astype(str).str.strip().str.capitalize()
                                mapping_poids_dow = df_charge_db.set_index("Temp_Jour_Nom")[col_poids_trouvee].to_dict()

                                df_valide["Temp_DayOfWeek_Num"] = df_valide["Datetime"].dt.dayofweek
                                df_valide["Temp_Jour_Nom"] = df_valide["Temp_DayOfWeek_Num"].map(mapping_jours_fr)
                                df_valide["Poids_Jour"] = df_valide["Temp_Jour_Nom"].map(mapping_poids_dow)

                                df_valide = df_valide.drop(columns=[col for col in ["Temp_DayOfWeek_Num", "Temp_Jour_Nom"] if col in df_valide.columns])

                            if "Poids_Jour" not in df_valide.columns or df_valide["Poids_Jour"].isna().any():
                                raise ValueError("Impossible d'associer un poids journalier valide à l'ensemble des lignes depuis la base de données.")

                            col_poids_heure_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["poids_heure", "poidsheure", "weight_hour", "poids_horaire"]), None)
                            col_heure_trouvee = next((c for c in df_charge_db.columns if c.lower() in ["heure", "hour", "horaire", "temps"]), None)

                            if col_heure_trouvee and col_poids_heure_trouvee:
                                df_charge_db["Temp_Heure_Num"] = pd.to_numeric(
                                    df_charge_db[col_heure_trouvee].astype(str).str.extract(r"(\d+)")[0], 
                                    errors="coerce"
                                )
                                mapping_poids_heure = df_charge_db.set_index("Temp_Heure_Num")[col_poids_heure_trouvee].to_dict()

                                df_valide["Temp_Heure_Num"] = df_valide["Datetime"].dt.hour
                                df_valide["Poids_Heure"] = df_valide["Temp_Heure_Num"].map(mapping_poids_heure)
                                
                                df_valide = df_valide.drop(columns=[col for col in ["Temp_Heure_Num"] if col in df_valide.columns])
                            else:
                                df_valide["Poids_Heure"] = POIDS_HEURE_PAR_DEFAUT

                            if "Poids_Heure" not in df_valide.columns or df_valide["Poids_Heure"].isna().any():
                                df_valide["Poids_Heure"] = df_valide["Poids_Heure"].fillna(POIDS_HEURE_PAR_DEFAUT)

                            df_valide["Jours_Dans_Mois"] = df_valide["Datetime"].dt.days_in_month

                            df_valide = filter_operating_hours(df_valide, start_hour=HEURE_DEBUT_SERVICE, end_hour=HEURE_FIN_SERVICE)
                            df_valide = construire_cadre_horaire(df_valide)
                            
                            st.session_state["df_valide"] = df_valide
                            
                            sla_val = float(params_db.get("target_sl", 0.8))
                            temps_sla_val = int(params_db.get("target_time", 20))
                            occup_val = float(params_db.get("max_occupancy", 0.85))
                            abs_val = float(params_db.get("absenteeism", 0.07))
                            conges_val = float(params_db.get("vacations", 0.11))

                            df_resultats, df_final = construire_tables_resultats(
                                df_valide,
                                dmt_defaut=dmt_val,
                                cible_qos=sla_val,
                                temps_qos=temps_sla_val,
                                occupation=occup_val,
                                absenteisme=abs_val,
                                conges=conges_val,
                            )
                            
                            st.session_state["df_resultats"] = df_resultats
                            st.session_state["df_final"] = df_final
                            st.session_state["simulation_lancee"] = True
                            
                            st.success("Configuration de la base chargée et alignée avec succès !")
                            st.rerun()
                        else:
                            st.error("Les données récupérées depuis la base sont vides.")
                    except Exception as e:
                        st.error(f"Erreur lors du chargement : {e}")
                else:
                    st.warning("Veuillez d'abord sélectionner une configuration valide dans la liste.")
        else:
            st.info("Aucune config en base.")

        if est_admin:
            st.markdown("---")
            st.header("✏️ Modifier une Config")
            
            configs_db_mod = recuperer_configurations_enregistrees()
            if configs_db_mod:
                options_mod_dict = {
                    f"ID {c['config_id']} - {c['call_type_code']} ({c['annee']})": c['config_id'] 
                    for c in configs_db_mod
                }
                
                choix_config_modif = st.selectbox(
                    "Sélectionner à modifier :", 
                    ["-- Choisir une config --"] + list(options_mod_dict.keys()), 
                    key="select_config_modif_db"
                )
                
                if choix_config_modif != "-- Choisir une config --":
                    id_a_modifier = options_mod_dict[choix_config_modif]
                    _, params_actuels = charger_donnees_simulation(id_a_modifier)
                    
                    with st.form(f"form_modif_config_{id_a_modifier}"):
                        st.subheader(f"Édition ID : {id_a_modifier}")
                        
                        nouveau_call_type = st.text_input("Type d'appel", value=params_actuels.get("call_type_code", ""))
                        nouvelle_annee = st.number_input("Année", value=int(params_actuels.get("annee", 2026)), step=1)
                        
                        new_dmt = st.slider("Durée Moyenne de Traitement / DMT (secondes)", 30, 600, int(params_actuels.get("target_aht", 130)), step=5)
                        new_sl = st.slider("SLA (%)", 50, 100, int(params_actuels.get("target_sl", 0.8) * 100)) / 100.0
                        new_time = st.slider("Temps SLA (s)", 10, 120, int(params_actuels.get("target_time", 20)))
                        new_occupancy = st.slider("Occupation (%)", 60, 100, int(params_actuels.get("max_occupancy", 0.85) * 100)) / 100.0
                        new_abs = st.slider("Absentéisme (%)", 0, 30, int(params_actuels.get("absenteeism", 0.07) * 100)) / 100.0
                        new_vac = st.slider("Congés (%)", 0, 30, int(params_actuels.get("vacations", 0.11) * 100)) / 100.0
                        
                        btn_submit_modif = st.form_submit_button("💾 Enregistrer", type="primary")
                        
                        if btn_submit_modif:
                            try:
                                modifier_configuration(
                                    config_id=id_a_modifier,
                                    target_sl=new_sl,
                                    target_time=new_time,
                                    max_occupancy=new_occupancy,
                                    absenteeism=new_abs,
                                    vacations=new_vac,
                                    target_aht=float(new_dmt),
                                    call_type_code=nouveau_call_type,
                                    annee=int(nouvelle_annee)
                                )
                                st.success(f"Config ID {id_a_modifier} mise à jour !")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Erreur de mise à jour : {e}")

            # ==========================================
            # SECTION : Supprimer une Configuration (Corrigée)
            # ==========================================
            st.markdown("---")
            st.header("🗑️ Supprimer une Config")
            
            configs_db_suppr = recuperer_configurations_enregistrees()
            if configs_db_suppr:
                options_suppr_dict = {
                    f"ID {c['config_id']} - {c['call_type_code']} ({c['annee']})": c['config_id'] 
                    for c in configs_db_suppr
                }
                
                choix_config_suppr = st.selectbox(
                    "Sélectionner à supprimer :", 
                    ["-- Choisir une config --"] + list(options_suppr_dict.keys()), 
                    key="select_config_suppr_db"
                )
                
                if choix_config_suppr != "-- Choisir une config --":
                    id_a_supprimer = options_suppr_dict[choix_config_suppr]
                    
                    if st.button("🚨 Confirmer la suppression", type="primary", key=f"btn_conf_suppr_{id_a_supprimer}"):
                        try:
                            nom_actuel = st.session_state.get("nom_fichier_charge", "")
                            est_config_courante = nom_actuel == f"BDD_Config_{id_a_supprimer}"
                            
                            supprimer_configuration(id_a_supprimer)
                            
                            if est_config_courante:
                                réinitialiser_etat_chargement()
                                st.success(f"Configuration ID {id_a_supprimer} supprimée. L'affichage a été réinitialisé.")
                            else:
                                st.success(f"Configuration ID {id_a_supprimer} supprimée avec succès !")
                                
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erreur lors de la suppression : {e}")
            else:
                st.info("Aucune configuration disponible à supprimer.")

            # ==========================================
            # SECTION : Supprimer par Année & Call Type (Corrigée)
            # ==========================================
            st.markdown("---")
            st.header("🗑️ Supprimer par Année & Call Type")
            
            configs_db_groupe = recuperer_configurations_enregistrees()
            if configs_db_groupe:
                annees_disponibles = sorted(list(set(c['annee'] for c in configs_db_groupe)))
                call_types_disponibles = sorted(list(set(c['call_type_code'] for c in configs_db_groupe if c.get('call_type_code'))))
                
                col_c1, col_c2 = st.columns(2)
                with col_c1:
                    annee_cible_suppr = st.selectbox("Année", options=annees_disponibles, key="suppr_annee_cible")
                with col_c2:
                    call_type_cible_suppr = st.selectbox("Call Type", options=call_types_disponibles, key="suppr_call_type_cible")
                
                if st.button("🚨 Supprimer données (Année & Call Type)", type="primary", key="btn_suppr_annee_calltype"):
                    try:
                        annee_en_cours = int(st.session_state.get("annee_selectionnee", 2026))
                        
                        supprimer_donnees_par_call_type_et_annee(
                            call_type_code=call_type_cible_suppr, 
                            annee=int(annee_cible_suppr)
                        )
                        
                        if int(annee_cible_suppr) == annee_en_cours:
                            réinitialiser_etat_chargement()
                            st.success(f"Données de l'année {annee_cible_suppr} supprimées. L'affichage a été réinitialisé.")
                        else:
                            st.success(f"Données de l'année {annee_cible_suppr} supprimées avec succès !")
                            
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erreur lors de la suppression groupée : {e}")
            else:
                st.info("Aucune donnée disponible pour la suppression groupée.")

        st.markdown("---")
        options_annee = [annee for annee in YEAR_CHOICES if annee != "Toutes les années"]
        if st.session_state["annee_selectionnee"] not in options_annee:
            st.session_state["annee_selectionnee"] = str(datetime.now().year)
        
        ancienne_annee = st.session_state["annee_selectionnee"]
        nouvelle_annee = st.selectbox(
            "Année du calendrier",
            options_annee,
            index=options_annee.index(ancienne_annee),
        )
        if nouvelle_annee != ancienne_annee:
            st.session_state["annee_selectionnee"] = nouvelle_annee

        curseur_dmt = st.slider("Durée Moyenne de Traitement / DMT (secondes)", 30, 600, 130, step=5)
        cible_qos = st.slider("Objectif de Service / SLA (%)", 50, 100, 80) / 100.0
        temps_qos = st.slider("Seuil de réponse SLA (secondes)", 10, 120, 20)
        max_occupation = st.slider("Taux d'occupation cible (%)", 60, 100, 85) / 100.0
        st.markdown("---")
        st.subheader("📉 Paramètres de Shrinkage")
        absenteisme = st.slider("Taux d'Absentéisme (%)", 0, 30, 7) / 100.0
        conges = st.slider("Taux de Congés Payés / CP (%)", 0, 30, 11) / 100.0

    if est_admin:
        expanded_state = not st.session_state.get("simulation_lancee", False) and not str(st.session_state.get("nom_fichier_charge") or "").startswith("BDD_Config_")

        with st.expander("📂 Importer ou modifier un fichier de distribution (Excel / CSV)", expanded=expanded_state):
            fichier_charge = st.file_uploader("Glissez-déposez votre fichier de distribution ici", type=["csv", "xlsx", "xls"])

            if fichier_charge is None:
                if st.session_state.get("nom_fichier_charge") is not None and not str(st.session_state.get("nom_fichier_charge") or "").startswith("BDD_Config_"):
                    réinitialiser_etat_chargement()
                    st.session_state["nom_fichier_charge"] = None
                    st.session_state["simulation_lancee"] = False
                    st.rerun()
            else:
                try:
                    annee_calendrier_choisie = int(st.session_state["annee_selectionnee"])
                    
                    if st.session_state.get("nom_fichier_charge") != fichier_charge.name:
                        st.cache_data.clear()  
                        réinitialiser_etat_chargement()  
                        st.session_state["nom_fichier_charge"] = fichier_charge.name
                        st.session_state["simulation_lancee"] = False
                        st.rerun()  

                    if st.session_state.get("df_entree") is None:
                        df_entree = charger_dataframe_entree_cache(fichier_charge, annee_calendrier_choisie)
                        st.session_state["df_entree"] = df_entree
                        df_entree_auto, mappage_infere = normalize_column_names(df_entree)
                        st.session_state["df_entree_auto"] = df_entree_auto
                        st.session_state["mappage_infere"] = mappage_infere
                    else:
                        df_entree = st.session_state.get("df_entree")
                        df_entree_auto = st.session_state.get("df_entree_auto")
                        mappage_infere = st.session_state.get("mappage_infere")

                    en_tetes_bruts = list(df_entree.columns)
                    champs_requis = ["Volume_Annuel", "Poids_Mois", "Poids_Jour", "Poids_Heure"]

                    onglet_mappage, onglet_sim = st.tabs(["1. Mapper les colonnes", "2. Simuler"])

                    with onglet_mappage:
                        st.markdown("**En-têtes détectés dans le fichier :**")
                        st.write(en_tetes_bruts)

                        st.markdown("**Associez chaque colonne obligatoire à une colonne du fichier :**")
                        for champ in champs_requis:
                            creer_selectbox_mappage(champ, en_tetes_bruts, mappage_infere, optionnel=False)

                    with onglet_sim:
                        df_valide = df_entree.copy()

                        mappage_selectionne = {
                            st.session_state.get(f"mappage_{champ}"): champ
                            for champ in champs_requis
                            if st.session_state.get(f"mappage_{champ}")
                        }
                        if mappage_selectionne:
                            df_valide = df_valide.rename(columns=mappage_selectionne)
                        else:
                            df_valide = df_entree_auto.copy()

                        etendu = executer_fonction_utilitaire_securisee(expand_distribution_file, df_valide, annee_calendrier_choisie)
                        if etendu is not None:
                            df_valide = etendu
                            st.info("Fichier de distribution étendu avec succès !")

                        df_valide = executer_fonction_utilitaire_securisee(parse_datetime, df_valide, annee_calendrier_choisie)
                        df_valide = fill_missing_with_global_defaults(df_valide, ["Volume_Annuel", "AHT", "Jours_Dans_Mois"])

                        if "Datetime" in df_valide.columns:
                            df_valide["Jours_Dans_Mois"] = df_valide["Datetime"].dt.days_in_month

                        if "Poids_Jour" not in df_valide.columns or df_valide["Poids_Jour"].isna().any():
                            raise ValueError("Le fichier chargé ne contient pas de poids journalier associé pour chaque ligne.")

                        validate_required_columns(df_valide)
                        validate_row_values(df_valide)
                        df_valide = filter_operating_hours(df_valide, start_hour=HEURE_DEBUT_SERVICE, end_hour=HEURE_FIN_SERVICE)
                        
                        if not df_valide.empty:
                            df_valide = construire_cadre_horaire(df_valide)
                            if not df_valide.empty:
                                st.success("✅ Fichier validé pour la simulation !")

                                st.markdown("---")
                                type_call_selectionne = st.selectbox(
                                    "Sélectionnez le type d'appel :",
                                    [
                                        "Appels clients Otis",
                                        "Appels clients NSA",
                                        "Appels téléalarmes Otis",
                                        "Appels téléalarmes NSA"
                                    ],
                                    key="selecteur_type_call"
                                )

                                if st.button("🚀 Calculer les Besoins Horaires", type="primary"):
                                    with st.spinner("Déroulement de la cascade, calculs Erlang-C et sauvegarde en base..."):
                                        
                                        user_id_courant = user_info.get("user_id", 1)
                                        
                                        sauvegarder_profil_excel(
                                            df_excel=df_valide, 
                                            call_type_code=type_call_selectionne, 
                                            annee=int(st.session_state["annee_selectionnee"]), 
                                            user_id=user_id_courant
                                        )

                                        sauvegarder_configuration(
                                            target_sl=cible_qos,
                                            target_time=temps_qos,
                                            max_occupancy=max_occupation,
                                            absenteeism=absenteisme,
                                            vacations=conges,
                                            target_aht=float(curseur_dmt),
                                            call_type_code=type_call_selectionne,
                                            annee=int(st.session_state["annee_selectionnee"])
                                        )

                                        df_resultats, df_final = construire_tables_resultats(
                                            df_valide,
                                            dmt_defaut=float(curseur_dmt),
                                            cible_qos=cible_qos,
                                            temps_qos=temps_qos,
                                            occupation=max_occupation,
                                            absenteisme=absenteisme,
                                            conges=conges,
                                        )
                                        st.session_state["df_resultats"] = df_resultats
                                        st.session_state["df_final"] = df_final
                                        st.session_state["simulation_lancee"] = True
                                        st.rerun()

                except Exception as exc:
                    st.error(f"Erreur lors du traitement des données : {exc}")
    else:
        st.info("💡 **Mode Utilisateur** : Veuillez sélectionner et charger une configuration existante depuis la base de données dans la barre latérale.")

    if not st.session_state["simulation_lancee"] or st.session_state.get("df_resultats") is None:
        return

    df_final = st.session_state.get("df_final")
    if df_final is None:
        return
    df_final = df_final.copy()
    
    annee_selectionnee = int(st.session_state["annee_selectionnee"])
    annees_donnees = df_final["Datetime"].dt.year.unique()
    
    if annee_selectionnee not in annees_donnees and len(annees_donnees) > 0:
        df_final["Datetime"] = df_final["Datetime"].apply(
            lambda dt: dt.replace(year=annee_selectionnee) if not (dt.month == 2 and dt.day == 29 and not calendar.isleap(annee_selectionnee)) else dt.replace(year=annee_selectionnee, day=28)
        )
        df_final["Mois_Seul"] = df_final["Datetime"].dt.month.apply(lambda m: MONTH_NAMES[m - 1])
        df_final["Jour_Nom"] = df_final["Datetime"].dt.dayofweek.map(WEEKDAY_NAMES)

    mois_disponibles = sorted(
        df_final["Mois_Seul"].unique(),
        key=lambda m: MONTH_NAMES.index(m) if m in MONTH_NAMES else 0
    )
    jours_disponibles = sorted(
        df_final["Jour_Nom"].unique(),
        key=lambda d: list(WEEKDAY_NAMES.values()).index(d) if d in WEEKDAY_NAMES.values() else 0
    )
    heures_disponibles = sorted(
        df_final["Datetime"].dt.hour.unique()
    )
    libelles_heures_disponibles = [f"{h}H" for h in heures_disponibles]

    st.subheader("🎚️ Sélection par mois/jour/heure")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Masquer/Afficher Filtre Mois"):
            st.session_state["afficher_selecteur_mois"] = not st.session_state["afficher_selecteur_mois"]
            st.rerun()
    with col2:
        if st.button("Masquer/Afficher Filtre Jour"):
            st.session_state["afficher_selecteur_jour"] = not st.session_state["afficher_selecteur_jour"]
            st.rerun()
    with col3:
        if st.button("Masquer/Afficher Filtre Heure"):
            st.session_state["afficher_selecteur_heure"] = not st.session_state["afficher_selecteur_heure"]
            st.rerun()

    if st.session_state["mois_selectionne"] not in MONTH_NAMES and st.session_state["mois_selectionne"] != "Tous les mois":
        st.session_state["mois_selectionne"] = "Tous les mois"
    if st.session_state["afficher_selecteur_mois"]:
        options_mois = ["Tous les mois"] + MONTH_NAMES
        index_mois = options_mois.index(st.session_state["mois_selectionne"]) if st.session_state["mois_selectionne"] in options_mois else 0
        st.session_state["mois_selectionne"] = st.selectbox("Sélectionner un mois :", options_mois, index=index_mois)

    if st.session_state["jour_selectionne"] not in ["Tous les jours"] + jours_disponibles:
        st.session_state["jour_selectionne"] = "Tous les jours"
    if st.session_state["afficher_selecteur_jour"]:
        options_jours = ["Tous les jours"] + jours_disponibles
        index_jour = options_jours.index(st.session_state["jour_selectionne"]) if st.session_state["jour_selectionne"] in options_jours else 0
        st.session_state["jour_selectionne"] = st.selectbox("Sélectionner un jour :", options_jours, index=index_jour)

    if st.session_state["heure_selectionnee"] not in ["Toutes les heures"] + libelles_heures_disponibles:
        st.session_state["heure_selectionnee"] = "Toutes les heures"
    if st.session_state["afficher_selecteur_heure"]:
        options_heures = ["Toutes les heures"] + libelles_heures_disponibles
        index_heure = options_heures.index(st.session_state["heure_selectionnee"]) if st.session_state["heure_selectionnee"] in options_heures else 0
        st.session_state["heure_selectionnee"] = st.selectbox("Sélectionner une heure :", options_heures, index=index_heure)

    df_selectionne = df_final.copy()
    df_selectionne = df_selectionne[df_selectionne["Datetime"].dt.hour != 21]

    if st.session_state["mois_selectionne"] != "Tous les mois":
        index_mois_num = MONTH_NAMES.index(st.session_state["mois_selectionne"]) + 1
        df_selectionne = df_selectionne[df_selectionne["Datetime"].dt.month == index_mois_num]

    df_selectionne = df_selectionne[df_selectionne["Datetime"].dt.year == annee_selectionnee]

    if st.session_state["jour_selectionne"] != "Tous les jours":
        df_selectionne = df_selectionne[df_selectionne["Jour_Nom"] == st.session_state["jour_selectionne"]]
    if st.session_state["heure_selectionnee"] != "Toutes les heures":
        heure_cible = int(st.session_state["heure_selectionnee"].rstrip("H"))
        df_selectionne = df_selectionne[df_selectionne["Datetime"].dt.hour == heure_cible]

    df_selectionne = df_selectionne.loc[:, ~df_selectionne.columns.duplicated()]

    st.write(f"Sélection actuelle : {st.session_state['mois_selectionne']} | {st.session_state['jour_selectionne']} | {st.session_state['heure_selectionnee']}")
    st.markdown("---")

    onglet_resultats, onglet_planification = st.tabs(["📊 Résultats et Visualisation", "📅 Planification Opérationnelle (Scheduling)"])

    with onglet_resultats:
        st.subheader("📋 Vue filtrée des résultats")
        if df_selectionne.empty:
            st.warning("Aucun résultat pour la sélection actuelle.")
        else:
            colonnes_affichage = [col for col in df_selectionne.columns if not col.endswith("_orig")]
            tableau_affichage = df_selectionne[colonnes_affichage].loc[:, ~df_selectionne[colonnes_affichage].columns.duplicated()]
            st.dataframe(tableau_affichage, use_container_width=True)
            creer_bouton_export_excel(tableau_affichage, "resultats_wfm.xlsx", "btn_export_resultats")

            st.markdown("---")
            st.subheader("🗓️ Synthèse - Peak / Max d'Agents Bruts (1ère Semaine du Mois)")

            if st.session_state["mois_selectionne"] != "Tous les mois":
                index_mois_num = MONTH_NAMES.index(st.session_state["mois_selectionne"]) + 1
                df_semaine1 = df_final[
                    (df_final["Datetime"].dt.year == annee_selectionnee) & 
                    (df_final["Datetime"].dt.month == index_mois_num)
                ].copy()
            else:
                premier_mois = df_final["Datetime"].dt.month.min()
                df_semaine1 = df_final[
                    (df_final["Datetime"].dt.year == annee_selectionnee) & 
                    (df_final["Datetime"].dt.month == premier_mois)
                ].copy()

            if not df_semaine1.empty:
                df_semaine1 = df_semaine1[df_semaine1["Datetime"].dt.day <= 7]

                recap_semaine1 = df_semaine1.groupby(
                    [df_semaine1["Datetime"].dt.date.rename("Date"), "Jour_Nom"]
                ).agg(
                    Max_Agents_Bruts=("NB_Agents_Bruts", "max")
                ).reset_index()

                recap_semaine1["Date"] = recap_semaine1["Date"].astype(str)
                recap_semaine1 = recap_semaine1.rename(columns={
                    "Date": "Date",
                    "Jour_Nom": "Jour de la semaine",
                    "Max_Agents_Bruts": "Nombre d'Agents Bruts (Max)"
                })

                st.dataframe(recap_semaine1, use_container_width=True, hide_index=True)
                creer_bouton_export_excel(recap_semaine1, "synthese_agents_max.xlsx", "btn_export_recap_semaine")
            else:
                st.info("Aucune donnée disponible pour calculer la première semaine du mois.")

            st.markdown("---")
            st.subheader("📈 Visualisation Analytique")
            plot_df = df_selectionne.copy().sort_values("Datetime")
            
            vue_annuelle = (
                st.session_state["mois_selectionne"] == "Tous les mois" 
                and st.session_state["jour_selectionne"] == "Tous les jours" 
                and st.session_state["heure_selectionnee"] == "Toutes les heures"
            )
            vue_mensuelle = (
                st.session_state["mois_selectionne"] != "Tous les mois" 
                and st.session_state["jour_selectionne"] == "Tous les jours" 
                and st.session_state["heure_selectionnee"] == "Toutes les heures"
            )
            
            if vue_annuelle:
                plot_df["Date_Group"] = plot_df["Datetime"].dt.to_period('M').dt.to_timestamp()
                plot_df = plot_df.groupby("Date_Group").agg({
                    "Volume_Calcule": "sum",
                    "ETP_En_Ligne": "mean",       
                    "NB_Agents_Bruts": "mean"     
                }).reset_index()
                plot_df["Label_X"] = plot_df["Date_Group"].dt.strftime("%B %Y")
                suffixe_titre = f" (Moyennes Mensuelles - {annee_selectionnee})"
                forme_ligne = "linear"
            elif vue_mensuelle:
                plot_df["Date_Group"] = plot_df["Datetime"].dt.to_period('D').dt.to_timestamp()
                plot_df = plot_df.groupby("Date_Group").agg({
                    "Volume_Calcule": "sum",
                    "ETP_En_Ligne": "mean",
                    "NB_Agents_Bruts": "mean"
                }).reset_index()
                plot_df["Label_X"] = plot_df["Date_Group"].dt.strftime("%d %b")
                suffixe_titre = " (Profil Moyen par Jour du Mois)"
                forme_ligne = "linear"
            else:
                plot_df["Label_X"] = plot_df["Datetime"].dt.strftime("%d/%m %H:00")
                suffixe_titre = " (Profil Temporel Sélectionné)"
                forme_ligne = "spline"

            fig = make_subplots(
                rows=2, cols=1, 
                shared_xaxes=True, 
                vertical_spacing=0.15,
                subplot_titles=(
                    f"1. Courbe de Charge - Volume d'Appels Reçus{suffixe_titre}", 
                    f"2. Effectif Instantané Requis (Simultané){suffixe_titre}"
                )
            )
            
            fig.add_trace(
                go.Scatter(
                    x=plot_df["Label_X"], 
                    y=plot_df["Volume_Calcule"], 
                    name="Volume d'appels",
                    line=dict(color="#1e3a8a", width=3, shape=forme_ligne),
                    fill='tozeroy', 
                    fillcolor='rgba(30, 58, 138, 0.08)'
                ),
                row=1, col=1
            )

            fig.add_trace(
                go.Bar(
                    x=plot_df["Label_X"], 
                    y=plot_df["NB_Agents_Bruts"], 
                    name="Besoin Brut Planifié (avec Shrinkage)",
                    marker_color="#f87171",
                    opacity=0.65
                ),
                row=2, col=1
            )

            fig.add_trace(
                go.Scatter(
                    x=plot_df["Label_X"], 
                    y=plot_df["ETP_En_Ligne"], 
                    name="Besoin Net en Ligne (Production pure)",
                    line=dict(color="#059669", width=3, shape=forme_ligne),
                    mode='lines+markers' if len(plot_df) < 50 else 'lines'
                ),
                row=2, col=1
            )

            fig.update_layout(
                height=700, 
                showlegend=True, 
                hovermode="x unified", 
                plot_bgcolor="#f8fafc",
                paper_bgcolor="rgba(0,0,0,0)",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1
                ),
                margin=dict(t=80, b=40, l=40, r=40)
            )

            fig.update_xaxes(
                type="category", 
                gridcolor="#e2e8f0", 
                tickangle=45 if len(plot_df) > 15 else 0,
                nticks=25
            )
            fig.update_yaxes(gridcolor="#e2e8f0")

            st.plotly_chart(fig, use_container_width=True)

    with onglet_planification:
        st.subheader("📅 Planning Continu")
        
        if df_selectionne.empty:
            st.warning("Aucuna donnée disponible pour planifier.")
        else:
            st.markdown("Ce planificateur calcule en continu les rotations de l'équipe sans aucune rupture temporelle pour la plage sélectionnée.")
            
            if st.button("🔄 Générer le Planning Continu", type="primary"):
                with st.spinner("Analyse des volumes et planification continue..."):
                    
                    df_planning_global, df_pauses_global = generer_planning_continu(
                        df_selectionne,
                        heure_debut=HEURE_DEBUT_SERVICE,
                        heure_fin=HEURE_FIN_SERVICE
                    )
                    
                    if df_planning_global.empty:
                        st.warning("Impossible de générer le planning. Assurez-vous d'avoir des volumes d'appels valides sur les périodes sélectionnées.")
                    else:
                        st.success("🎉 Calcul Réussi ! Le planning est désormais continu et parfaitement unifié.")
                        
                        st.markdown("### 📋 1. Grille des Shifts (Une ligne par agent)")
                        st.dataframe(df_planning_global, use_container_width=True, hide_index=True)
                        creer_bouton_export_excel(df_planning_global, "grille_shifts.xlsx", "btn_export_shifts")
                        
                        st.markdown("### ☕ 2. Horaires des pauses associés")
                        st.dataframe(df_pauses_global, use_container_width=True, hide_index=True)
                        creer_bouton_export_excel(df_pauses_global, "horaires_pauses.xlsx", "btn_export_pauses")


if __name__ == "__main__":
    main()