import pyodbc
import pandas as pd

def get_db_connection():
    """Établit et retourne une connexion à la base de données SQL Server."""
    server = 'localhost'
    database = 'WFM_Erlang_DB'
    conn_str = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};Trusted_Connection=yes;'
    return pyodbc.connect(conn_str)

def sauvegarder_configuration(target_sl, target_time, max_occupancy, absenteeism, vacations, target_aht, call_type_code, annee):
    """Vérifie si la configuration existe déjà pour cette année et ce type d'appel, sinon l'enregistre dans wfm_configurations et retourne le config_id."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Vérifier si une configuration identique existe déjà pour la même année, le type d'appel et target_aht
    query_check = """
        SELECT config_id FROM wfm_configurations 
        WHERE target_sl = ? AND target_time = ? AND max_occupancy = ? AND absenteeism = ? AND vacations = ? AND target_aht = ? AND call_type_code = ? AND annee = ?
    """
    cursor.execute(query_check, (target_sl, target_time, max_occupancy, absenteeism, vacations, target_aht, call_type_code, annee))
    existing = cursor.fetchone()
    
    if existing:
        config_id = existing[0]
        conn.close()
        return config_id

    # 2. Sinon, on l'insère en intégrant target_aht et en reliant le code du type d'appel et l'année
    query_insert = """
        INSERT INTO wfm_configurations (target_sl, target_time, max_occupancy, absenteeism, vacations, target_aht, call_type_code, annee)
        OUTPUT INSERTED.config_id
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    cursor.execute(query_insert, (target_sl, target_time, max_occupancy, absenteeism, vacations, target_aht, call_type_code, annee))
    config_id = cursor.fetchone()[0]
    conn.commit()
    conn.close()
    return config_id

def modifier_configuration(config_id: int, target_sl: float, target_time: int, max_occupancy: float, absenteeism: float, vacations: float, target_aht: float, call_type_code: str, annee: int):
    """Met à jour une configuration existante et met à jour directement le couple (call_type_code, annee) dans call_types et les tables associées."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # 1. Récupérer l'ancien couple associé à cette configuration pour pouvoir le modifier
        cursor.execute(
            "SELECT call_type_code, annee FROM wfm_configurations WHERE config_id = ?", 
            (config_id,)
        )
        old_row = cursor.fetchone()
        
        if old_row:
            old_call_type, old_annee = old_row[0], old_row[1]
            
            # 2. Si le couple change, on met à jour directement la ligne existante dans call_types et les tables dépendantes
            if old_call_type != call_type_code or old_annee != annee:
                
                # A. Mettre à jour la table parente dbo.call_types
                cursor.execute("""
                    UPDATE dbo.call_types 
                    SET call_type_code = ?, annee = ? 
                    WHERE call_type_code = ? AND annee = ?
                """, (call_type_code, annee, old_call_type, old_annee))
                
                # B. Mettre à jour les tables de profils associées
                tables_profiles = [
                    "dbo.profils_mensuels", 
                    "dbo.profils_journaliers", 
                    "dbo.profils_horaires"
                ]
                for table in tables_profiles:
                    try:
                        cursor.execute(f"""
                            UPDATE {table} 
                            SET call_type_code = ?, annee = ? 
                            WHERE call_type_code = ? AND annee = ?
                        """, (call_type_code, annee, old_call_type, old_annee))
                    except Exception:
                        pass

        # 3. Mettre à jour la configuration elle-même dans wfm_configurations
        query_update = """
            UPDATE wfm_configurations 
            SET target_sl = ?, target_time = ?, max_occupancy = ?, absenteeism = ?, vacations = ?, target_aht = ?, call_type_code = ?, annee = ?
            WHERE config_id = ?
        """
        cursor.execute(query_update, (target_sl, target_time, max_occupancy, absenteeism, vacations, target_aht, call_type_code, annee, config_id))
        
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def supprimer_configuration(config_id: int):
    """Supprime une configuration de la table wfm_configurations en fonction de son config_id."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        query_delete = "DELETE FROM wfm_configurations WHERE config_id = ?"
        cursor.execute(query_delete, (config_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def supprimer_donnees_par_call_type_et_annee(call_type_code: str, annee: int):
    """
    Supprime le type d'appel de la table parente 'call_types' ainsi que toutes 
    les données et configurations associées (profils, wfm_configurations, etc.)
    pour un couple (call_type_code, annee) donné.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Supprimer les configurations associées dans wfm_configurations
        cursor.execute("DELETE FROM wfm_configurations WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
        
        # 2. Supprimer les profils associés dans les tables enfants
        cursor.execute("DELETE FROM dbo.profils_mensuels WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
        cursor.execute("DELETE FROM dbo.profils_journaliers WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
        cursor.execute("DELETE FROM dbo.profils_horaires WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
        
        # 3. Supprimer de la table parente principale dbo.call_types
        cursor.execute("DELETE FROM dbo.call_types WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
        
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def sauvegarder_profil_excel(df_excel, call_type_code="STANDARD", annee=2026, user_id=1):
    """Enregistre les données du fichier Excel dans les tables normalisées (call_types, profils_mensuels, etc.)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Récupérer le volume annuel (généralement présent sur la première ligne ou global)
    volume_annuel = 0
    if "Volume_Annuel" in df_excel.columns:
        val_vol = df_excel["Volume_Annuel"].dropna()
        if not val_vol.empty:
            volume_annuel = int(val_vol.iloc[0])

    # 1. Gérer la table parente 'call_types' (Insertion ou mise à jour si le couple call_type_code + annee existe déjà)
    cursor.execute("""
        IF EXISTS (SELECT 1 FROM dbo.call_types WHERE call_type_code = ? AND annee = ?)
            UPDATE dbo.call_types SET volume_annuel = ?, uploaded_by = ? WHERE call_type_code = ? AND annee = ?
        ELSE
            INSERT INTO dbo.call_types (call_type_code, annee, volume_annuel, uploaded_by) VALUES (?, ?, ?, ?)
    """, (call_type_code, annee, volume_annuel, user_id, call_type_code, annee, call_type_code, annee, volume_annuel, user_id))

    # 2. Nettoyer les anciennes lignes enfants pour ce couple (pour éviter l'accumulation en cas de ré-upload)
    cursor.execute("DELETE FROM dbo.profils_mensuels WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
    cursor.execute("DELETE FROM dbo.profils_journaliers WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))
    cursor.execute("DELETE FROM dbo.profils_horaires WHERE call_type_code = ? AND annee = ?", (call_type_code, annee))

    # 3. Insérer les profils mensuels (sans doublons)
    if "Mois" in df_excel.columns and "Poids_Mois" in df_excel.columns:
        df_mois = df_excel[["Mois", "Poids_Mois"]].dropna().drop_duplicates()
        for _, row in df_mois.iterrows():
            cursor.execute("""
                INSERT INTO dbo.profils_mensuels (call_type_code, annee, mois, poids_mois)
                VALUES (?, ?, ?, ?)
            """, (call_type_code, annee, str(row["Mois"]), float(row["Poids_Mois"])))

    # 4. Insérer les profils journaliers (sans doublons)
    if "Jour" in df_excel.columns and "Poids_Jour" in df_excel.columns:
        df_jour = df_excel[["Jour", "Poids_Jour"]].dropna().drop_duplicates()
        for _, row in df_jour.iterrows():
            cursor.execute("""
                INSERT INTO dbo.profils_journaliers (call_type_code, annee, jour, poids_jour)
                VALUES (?, ?, ?, ?)
            """, (call_type_code, annee, str(row["Jour"]), float(row["Poids_Jour"])))

    # 5. Insérer les profils horaires (sans doublons)
    if "Heure" in df_excel.columns and "Poids_Heure" in df_excel.columns:
        df_heure = df_excel[["Heure", "Poids_Heure"]].dropna().drop_duplicates()
        for _, row in df_heure.iterrows():
            cursor.execute("""
                INSERT INTO dbo.profils_horaires (call_type_code, annee, heure, poids_heure)
                VALUES (?, ?, ?, ?)
            """, (call_type_code, annee, str(row["Heure"]), float(row["Poids_Heure"])))

    conn.commit()
    conn.close()

# =====================================================================
# FONCTIONS DE CONFIGURATION ET CHARGEMENT
# =====================================================================

def recuperer_configurations_enregistrees():
    """Récupère la liste de toutes les configurations enregistrées (ID, Année, Type d'appel)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    query = """
        SELECT config_id, annee, call_type_code 
        FROM wfm_configurations 
        ORDER BY config_id DESC
    """
    cursor.execute(query)
    rows = cursor.fetchall()
    columns = [column[0] for column in cursor.description]
    df_configs = pd.DataFrame.from_records(rows, columns=columns)
    conn.close()
    return df_configs.to_dict(orient="records")


def charger_donnees_simulation(config_id):
    """Charge les paramètres de configuration et les profils associés depuis la base de données."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Récupérer la configuration spécifique via son config_id (inclut target_aht)
    query_config = "SELECT * FROM wfm_configurations WHERE config_id = ?"
    cursor.execute(query_config, (config_id,))
    row_config = cursor.fetchone()
    
    if not row_config:
        conn.close()
        return None, {}
        
    cols_config = [column[0] for column in cursor.description]
    df_config = pd.DataFrame([list(row_config)], columns=cols_config)
    
    params = df_config.iloc[0].to_dict()
    call_type_code = params.get("call_type_code")
    annee = params.get("annee")
    
    # 2. Récupérer les données depuis call_types et les tables de profils associées pour reconstruire un DataFrame complet
    query_donnees = """
        SELECT 
            c.volume_annuel AS Volume_Annuel,
            m.mois AS Mois, m.poids_mois AS Poids_Mois,
            j.jour AS Jour, j.poids_jour AS Poids_Jour,
            h.heure AS Heure, h.poids_heure AS Poids_Heure
        FROM dbo.call_types c
        LEFT JOIN dbo.profils_mensuels m ON c.call_type_code = m.call_type_code AND c.annee = m.annee
        LEFT JOIN dbo.profils_journaliers j ON c.call_type_code = j.call_type_code AND c.annee = j.annee
        LEFT JOIN dbo.profils_horaires h ON c.call_type_code = h.call_type_code AND c.annee = h.annee
        WHERE c.call_type_code = ? AND c.annee = ?
    """
    cursor.execute(query_donnees, (call_type_code, annee))
    rows_data = cursor.fetchall()
    cols_data = [column[0] for column in cursor.description]
    df_resultat = pd.DataFrame.from_records(rows_data, columns=cols_data)
    
    conn.close()
    return df_resultat, params

# =====================================================================
# FONCTION D'AUTHENTIFICATION
# =====================================================================

def verifier_authentification(username: str, password_saisi: str):
    """
    Vérifie l'existence de l'utilisateur dans la table [users], 
    valide son mot de passe et retourne ses informations si correct.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            u.user_id, 
            u.username, 
            u.password_hash, 
            u.first_name, 
            u.last_name, 
            u.is_active, 
            r.code AS role_code, 
            r.label AS role_label
        FROM [users] u
        JOIN [roles] r ON u.role_id = r.role_id
        WHERE u.username = ?
    """
    cursor.execute(query, (username,))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return {"succes": False, "message": "Nom d'utilisateur introuvable."}
        
    columns = [column[0] for column in cursor.description]
    user_info = dict(zip(columns, row))
    conn.close()
    
    # Vérification du statut actif
    if user_info["is_active"] != 1:
        return {"succes": False, "message": "Ce compte utilisateur est désactivé."}
        
    # Vérification du mot de passe 
    if password_saisi != user_info["password_hash"]:
        return {"succes": False, "message": "Mot de passe incorrect."}
        
    return {"succes": True, "user": user_info}