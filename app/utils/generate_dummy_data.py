import os
import pandas as pd
import numpy as np

def generate_data():
    print("⏳ Génération des fausses données conformes à l'image...")
    
    # 1. Créer une plage complète de Datetime pour la journée d'aujourd'hui
    # freq="15min" crée les intervalles de 15 minutes automatiquement
    all_datetimes = pd.date_range(start="2026-07-03 00:00", end="2026-07-03 23:45", freq="15min")
    
    # 2. Filtrer pour ne garder que la plage 06:00 - 21:00 inclus
    datetimes = [dt for dt in all_datetimes if dt.hour >= 6 and (dt.hour < 21 or (dt.hour == 21 and dt.minute == 0))]
    
    # 3. Générer le volume d'appels et l'AHT (comme vu ensemble)
    np.random.seed(42)
    base_calls = [30 if (dt.hour < 9 or dt.hour > 18) else 60 for dt in datetimes]
    volumes = [int(np.random.poisson(base)) for base in base_calls]
    aht = [float(int(np.random.normal(180, 20))) for _ in datetimes] # Type float comme demandé
    
    # 4. Assembler le tableau en respectant EXACTEMENT les types d'entrée de l'image
    df = pd.DataFrame({
        "Datetime": datetimes,  # Type datetime64
        "Volume": volumes,      # Type int
        "AHT": aht             # Type float
    })
    
    os.makedirs("data", exist_ok=True)
    chemin_fichier = os.path.join("data", "previsions_test.csv")
    df.to_csv(chemin_fichier, index=False)
    print(f"✅ Fichier de base 100% conforme créé : {chemin_fichier}")

if __name__ == "__main__":
    generate_data()