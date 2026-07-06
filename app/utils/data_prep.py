import os
import pandas as pd

def load_and_clean_data(file_path):
    """
    Importe, nettoie et valide les données WFM d'entrée (CSV ou Excel)
    conformément aux exigences de l'image_04a6d4.png
    """
    print(f"📂 Chargement du fichier : {file_path}")
    
    # 1. Gestion de l'extension (CSV ou Excel)
    _, file_extension = os.path.splitext(file_path)
    if file_extension.lower() in ['.xlsx', '.xls']:
        df = pd.read_excel(file_path)
    elif file_extension.lower() == '.csv':
        df = pd.read_csv(file_path)
    else:
        raise ValueError("❌ Format de fichier non supporté. Utilisez un fichier .csv ou .xlsx")
        
    # 2. Nettoyage et renommage flexible si nécessaire
    # (S'assure que même si les colonnes ont des minuscules, le script s'adapte)
    rename_dict = {}
    for col in df.columns:
        if col.lower() == 'datetime': rename_dict[col] = 'Datetime'
        elif col.lower() == 'volume': rename_dict[col] = 'Volume'
        elif col.lower() == 'aht': rename_dict[col] = 'AHT'
    df = df.rename(columns=rename_dict)
    
    # Vérification des colonnes obligatoires
    required_cols = ['Datetime', 'Volume', 'AHT']
    for col in required_cols:
        if col not in df.columns:
            raise KeyError(f"❌ La colonne obligatoire '{col}' est manquante dans le fichier.")

    # 3. Gestion des NaN (Valeurs manquantes)
    # Si le Volume est vide, on considère qu'il est de 0. Si l'AHT est vide, on applique 180s par défaut.
    df['Volume'] = df['Volume'].fillna(0).astype(int)
    df['AHT'] = df['AHT'].fillna(180.0).astype(float)
    
    # 4. Typage des dates (datetime64)
    df['Datetime'] = pd.to_datetime(df['Datetime'], errors='coerce')
    
    # Suppression des lignes où la date n'a pas pu être convertie (lignes corrompues)
    df = df.dropna(subset=['Datetime'])
    
    print(f"✅ Nettoyage terminé. {len(df)} lignes prêtes pour le moteur Erlang C.")
    return df

if __name__ == "__main__":
    # Petit test rapide pour vérifier que le script s'exécute sans planter
    test_path = os.path.join("data", "previsions_test.csv")
    if os.path.exists(test_path):
        clean_df = load_and_clean_data(test_path)
        print(clean_df.head())