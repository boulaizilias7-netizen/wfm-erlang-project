import os
import pandas as pd
import numpy as np

def aggregate_time_series():
    """Approche Mercredi : Utilisation de .resample()"""
    print("📅 [Mercredi] Début du ré-échantillonnage (Resampling) des données...")
    
    input_path = os.path.join("data", "resultats_erlang.csv")
    if not os.path.exists(input_path):
        print("❌ Erreur : 'resultats_erlang.csv' introuvable.")
        return

    df = pd.read_csv(input_path)
    df["Datetime"] = pd.to_datetime(df["Datetime"])
    df.set_index("Datetime", inplace=True)
    
    daily_df = df.resample("D").agg({
        "Volume": "sum",
        "AHT": "mean",
        "Traffic": "mean",
        "Agents_Bruts": "max",
        "Agents_Nets": "max",
        "Occupation": "mean",
        "SLA_Prevu": "mean"
    })
    
    _format_and_save(daily_df, "resultats_journaliers_resample.csv")


def aggregate_with_groupby():
    """Approche Jeudi : Utilisation de .groupby()"""
    print("📊 [Jeudi] Agrégation des données via .groupby()...")
    
    input_path = os.path.join("data", "resultats_erlang.csv")
    if not os.path.exists(input_path):
        print("❌ Erreur : 'resultats_erlang.csv' introuvable.")
        return

    df = pd.read_csv(input_path)
    df["Datetime"] = pd.to_datetime(df["Datetime"])
    
    # Pour .groupby(), pas besoin d'index temporel ! On extrait la date brute (AAAA-MM-JJ)
    df["DateOnly"] = df["Datetime"].dt.date
    
    # Regroupement SQL-like par la colonne DateOnly
    daily_df = df.groupby("DateOnly").agg({
        "Volume": "sum",
        "AHT": "mean",
        "Traffic": "mean",
        "Agents_Bruts": "max",
        "Agents_Nets": "max",
        "Occupation": "mean",
        "SLA_Prevu": "mean"
    })
    
    # Harmoniser le nom de l'index pour la fonction de sauvegarde
    daily_df.index.name = "Date"
    _format_and_save(daily_df, "resultats_journaliers.csv")


def _format_and_save(daily_df, filename):
    """Fonction interne pour nettoyer, arrondir et sauvegarder"""
    daily_df["AHT"] = np.round(daily_df["AHT"], 1)
    daily_df["Traffic"] = np.round(daily_df["Traffic"], 2)
    daily_df["Agents_Nets"] = np.round(daily_df["Agents_Nets"], 1)
    daily_df["Occupation"] = np.round(daily_df["Occupation"], 4)
    daily_df["SLA_Prevu"] = np.round(daily_df["SLA_Prevu"], 4)
    
    daily_df = daily_df.reset_index()
    output_path = os.path.join("data", filename)
    daily_df.to_csv(output_path, index=False)
    
    print(f"🎯 Fichier généré : {output_path}")
    print(daily_df.to_string(index=False), "\n")


if __name__ == "__main__":
    # On lance les deux méthodes pour valider Jeudi !
    aggregate_time_series()
    aggregate_with_groupby()