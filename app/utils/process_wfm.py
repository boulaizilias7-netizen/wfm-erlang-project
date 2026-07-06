import os
import sys
import math
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.core.erlang_math import calculate_agents_required, calculate_erlang_c
# Import de notre nouveau script de nettoyage
from app.utils.data_prep import load_and_clean_data

def process_pipeline():
    print("⏳ Démarrage du pipeline avec nettoyage des données...")
    
    input_path = os.path.join("data", "previsions_test.csv")
    if not os.path.exists(input_path):
        print("❌ Erreur : Le fichier de prévision est introuvable.")
        return
        
    # Utilisation du nouveau script d'import et de nettoyage (Pandas / Openpyxl)
    df = load_and_clean_data(input_path)
    
    # --- CALCULS ERLANG C ---
    df["Traffic"] = (df["Volume"] * df["AHT"]) / 900
    
    print("🧮 Calcul du besoin en Agents_Bruts...")
    df["Agents_Bruts"] = df.apply(
        lambda row: int(calculate_agents_required(row["Volume"], row["AHT"])), axis=1
    )
    
    shrinkage = 0.30  
    df["Agents_Nets"] = df["Agents_Bruts"] / (1 - shrinkage)
    
    df["Occupation"] = df.apply(
        lambda row: float(row["Traffic"] / row["Agents_Bruts"]) if row["Agents_Bruts"] > 0 else 0.0, axis=1
    )
    
    def get_final_sla(row):
        if row["Volume"] == 0 or row["Agents_Bruts"] == 0:
            return 1.0
        pw = calculate_erlang_c(row["Traffic"], int(row["Agents_Bruts"]))
        return float(1 - pw * math.exp(-(row["Agents_Bruts"] - row["Traffic"]) * (20 / row["AHT"])))

    df["SLA_Prevu"] = df.apply(get_final_sla, axis=1)
    
    # Nettoyage des décimales
    df["AHT"] = df["AHT"].round(1)
    df["Traffic"] = df["Traffic"].round(2)
    df["Agents_Nets"] = df["Agents_Nets"].round(1)
    df["Occupation"] = df["Occupation"].round(4)
    df["SLA_Prevu"] = df["SLA_Prevu"].round(4)
    
    output_path = os.path.join("data", "resultats_erlang.csv")
    df.to_csv(output_path, index=False)
    print(f"🎯 Pipeline exécuté avec succès ! Fichier final mis à jour : {output_path}")

if __name__ == "__main__":
    process_pipeline()