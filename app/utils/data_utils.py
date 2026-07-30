import re
import pandas as pd
import streamlit as st

COLUMN_ALIASES = {
    "Datetime": ["datetime"],
    "Date": ["date", "jour"],
    "Heure": ["heure", "hour", "time"],
    "Volume_Annuel": [
        "volumeannuel",
        "annualvolume",
        "volumeann",
        "volumeannuel",
    ],
    "Volume_Heure": [
        "volumeheure",
        "hourlyvolume",
        "volume_horaire",
        "appels",
        "calls",
        "nombreappels",
        "appelshoraire",
        "flux",
        "volume",
    ],
    "Poids_Mois": [
        "poidsmois",
        "monthlyweight",
        "monthweight",
        "pourcentagemois",
        "pourcentmois",
        "mois",
    ],
    "Poids_Jour": [
        "poidsjour",
        "dailyweight",
        "dayweight",
        "pourcentagejour",
        "pourcentagejours",
        "jours",
    ],
    "Poids_Heure": [
        "poidsheure",
        "hourlyweight",
        "weightheure",
        "pourcentageheure",
        "pourcentageheures",
        "heures",
        "heure",
    ],
    "Jours_Dans_Mois": [
        "joursdansmois",
        "joursdudansmois",
        "daysinmonth",
        "joursmois",
        "jours/mois",
    ],
    "AHT": ["aht", "dmt", "tempsmoyendetraitemen", "tempsmoyen"],
}

FRENCH_MONTHS = {
    "janvier": "01",
    "janv": "01",
    "février": "02",
    "fevrier": "02",
    "fév": "02",
    "fev": "02",
    "mars": "03",
    "avril": "04",
    "mai": "05",
    "juin": "06",
    "juillet": "07",
    "août": "08",
    "aout": "08",
    "septembre": "09",
    "sept": "09",
    "octobre": "10",
    "novembre": "11",
    "décembre": "12",
    "decembre": "12",
    "déc": "12",
    "dec": "12",
}

FRENCH_WEEKDAYS = {
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
}


def clean_header_name(name):
    if name is None:
        return ""
    cleaned = str(name).strip().lower()
    cleaned = re.sub(r"[%\s_]+", "", cleaned)
    return cleaned


def infer_column_mapping(df):
    mapping = {}
    found = set()
    cleaned_headers = {col: clean_header_name(col) for col in df.columns}
    has_datetime = any(cleaned_headers[col] == "datetime" for col in df.columns)
    has_date = any(cleaned_headers[col] == "date" for col in df.columns)
    has_heure = any(cleaned_headers[col] == "heure" for col in df.columns)
    is_time_series = has_datetime or (has_date and has_heure)

    def assign(col, canonical):
        if canonical not in found:
            mapping[col] = canonical
            found.add(canonical)
            return True
        return False

    for col, cleaned in cleaned_headers.items():
        if cleaned in ["volumeheure", "volume_horaire", "hourlyvolume", "callvolume", "appelshoraire", "nombreappels", "appels", "calls"]:
            assign(col, "Volume_Heure")
            continue
        if cleaned == "volume" and is_time_series:
            assign(col, "Volume_Heure")
            continue
        if cleaned in ["volumeannuel", "volumeann", "annualvolume", "volume_annuel", "annual_volume"]:
            assign(col, "Volume_Annuel")
            continue

        for canonical, aliases in COLUMN_ALIASES.items():
            if cleaned == canonical.lower() or cleaned in aliases:
                assign(col, canonical)
                break

    if "Volume_Heure" not in found:
        for col, cleaned in cleaned_headers.items():
            if cleaned == "volume" and is_time_series:
                assign(col, "Volume_Heure")
                break

    return mapping


def normalize_column_names(df):
    mapping = infer_column_mapping(df)
    return df.rename(columns=mapping), mapping


def normalize_number(value):
    if pd.isna(value):
        return None
    if isinstance(value, str):
        cleaned = value.replace("%", "").replace(" ", "").replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None
    try:
        return float(value)
    except Exception:
        return None


# --- FONCTION CORRIGÉE POUR LE BUG DE 6H (0.74%) ---
def normalize_weight(value):
    if pd.isna(value):
        return None
        
    # Si la valeur contient le symbole "%", on la force à diviser par 100
    if isinstance(value, str) and "%" in value:
        num = normalize_number(value)
        if num is not None:
            return num / 100.0

    num = normalize_number(value)
    if num is None:
        return None
        
    # Sécurité pour les nombres bruts déjà convertis ou non-pourcentages
    if 0 <= num <= 1:
        return num
    if 1 < num <= 100:
        return num / 100.0
    return num


def fill_missing_with_global_defaults(df, columns):
    df = df.copy()
    for column in columns:
        if column not in df.columns:
            continue
        first_valid = None
        for value in df[column]:
            if normalize_number(value) is not None:
                first_valid = value
                break
        if first_valid is None:
            continue

        def fill(value):
            return value if normalize_number(value) is not None else first_valid

        df[column] = df[column].apply(fill)
    return df


def is_percentage_column(col_name):
    raw = str(col_name).lower()
    return any(token in raw for token in ["%", "pourcent", "percent", "pct", "poids", "weight"])  


def find_distribution_columns(df):
    volume_col = None
    month_col = None
    month_weight_col = None
    day_col = None
    day_weight_col = None
    hour_col = None
    hour_weight_col = None

    for col in df.columns:
        cleaned = clean_header_name(col)
        raw = str(col).lower()

        if volume_col is None and "volume" in cleaned:
            volume_col = col

        if "mois" in cleaned:
            if is_percentage_column(col):
                month_weight_col = col
            elif month_col is None:
                month_col = col

        if "jour" in cleaned or "day" in cleaned:
            if is_percentage_column(col):
                day_weight_col = col
            elif day_col is None:
                day_col = col

        if "heure" in cleaned or "hour" in cleaned:
            if is_percentage_column(col):
                hour_weight_col = col
            elif hour_col is None:
                hour_col = col

    if all([volume_col, month_col, month_weight_col, day_col, day_weight_col, hour_col, hour_weight_col]):
        return {
            "volume": volume_col,
            "month": month_col,
            "month_weight": month_weight_col,
            "day": day_col,
            "day_weight": day_weight_col,
            "hour": hour_col,
            "hour_weight": hour_weight_col,
        }
    return None


def find_hourly_volume_column(df):
    if "Volume_Heure" in df.columns:
        return "Volume_Heure"

    candidates = []
    name_tokens = ["volume", "appel", "calls", "nb", "nombre", "count", "vol"]
    bad_tokens = ["ann", "annual", "annuel", "year"]
    for col in df.columns:
        cleaned = clean_header_name(col)
        if any(tok in cleaned for tok in name_tokens):
            candidates.append((col, cleaned))

    for col, cleaned in candidates:
        if any(b in cleaned for b in bad_tokens):
            continue
        non_null = df[col].dropna()
        if non_null.empty:
            continue
        nums = [normalize_number(v) for v in non_null.iloc[:200]]
        nums = [n for n in nums if n is not None]
        if not nums:
            continue
        mean_val = sum(nums) / len(nums)
        if mean_val < 10000:
            return col

    for col in df.columns:
        if is_percentage_column(col):
            continue
        non_null = df[col].dropna()
        if non_null.empty:
            continue
        convertable = 0
        total = 0
        magnitudes = []
        for v in non_null.iloc[:200]:
            total += 1
            n = normalize_number(v)
            if n is not None:
                convertable += 1
                magnitudes.append(n)
        if total > 0 and convertable / total > 0.8:
            mean_val = sum(magnitudes) / len(magnitudes) if magnitudes else float('inf')
            if mean_val < 10000 and not any(b in clean_header_name(col) for b in bad_tokens):
                return col

    return None


def build_datetimes_for_month_day_hour(month_name, day_name, hour_text, year):
    month_number = None
    lower_month = str(month_name).strip().lower()
    for name, number in FRENCH_MONTHS.items():
        if lower_month == name:
            month_number = int(number)
            break
    if month_number is None:
        try:
            month_number = int(lower_month)
        except ValueError:
            return []

    day_names_map = {
        "lundi": 0,
        "mardi": 1,
        "mercredi": 2,
        "jeudi": 3,
        "vendredi": 4,
        "samedi": 5,
        "dimanche": 6,
    }
    raw_day = str(day_name).strip().lower()
    weekday = day_names_map.get(raw_day)

    hour_value = normalize_time_string(hour_text)
    try:
        hour = int(str(hour_value).replace("h", "").split(":")[0])
    except ValueError:
        return []

    days_in_month = pd.Timestamp(year=year, month=month_number, day=1).days_in_month
    datetimes = []

    if weekday is not None:
        for day in range(1, days_in_month + 1):
            candidate = pd.Timestamp(year=year, month=month_number, day=day, hour=hour)
            if candidate.weekday() == weekday:
                datetimes.append(candidate.to_pydatetime())
    else:
        try:
            day_of_month = int(raw_day)
        except ValueError:
            return []
        if 1 <= day_of_month <= days_in_month:
            datetimes.append(pd.Timestamp(year=year, month=month_number, day=day_of_month, hour=hour).to_pydatetime())

    return datetimes


def normalize_time_string(value):
    text = str(value).strip().lower()
    text = re.sub(r"[^0-9:]+", ":", text).strip(":")
    if ":" not in text and text:
        text = f"{text}:00"
    return text


def normalize_french_date_string(value, default_year=2026):
    if value is None:
        return ""
    text = str(value).strip().lower()
    if not text:
        return ""

    if text in FRENCH_WEEKDAYS:
        return text

    for month_name, month_number in FRENCH_MONTHS.items():
        text = re.sub(rf"\b{re.escape(month_name)}\b", month_number, text)

    for weekday in FRENCH_WEEKDAYS:
        text = re.sub(rf"\b{re.escape(weekday)}\b", "", text)

    text = re.sub(r"[^0-9/\-\. ]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    parts = text.split()
    if len(parts) >= 2 and not any(len(part) == 4 and part.isdigit() for part in parts):
        text = f"{text} {default_year}"

    return text


def parse_french_dayhour(date_values, hour_values, default_year=2026):
    first_monday = pd.Timestamp(f"{default_year}-01-01")
    first_monday = first_monday + pd.Timedelta(days=(7 - first_monday.weekday()) % 7)
    weekday_dates = {
        "lundi": first_monday,
        "mardi": first_monday + pd.Timedelta(days=1),
        "mercredi": first_monday + pd.Timedelta(days=2),
        "jeudi": first_monday + pd.Timedelta(days=3),
        "vendredi": first_monday + pd.Timedelta(days=4),
        "samedi": first_monday + pd.Timedelta(days=5),
        "dimanche": first_monday + pd.Timedelta(days=6),
    }
    dates = []
    for date_val, hour_val in zip(date_values.astype(str), hour_values.astype(str)):
        date_key = str(date_val).strip().lower()
        date_value = weekday_dates.get(date_key)
        hour_text = str(hour_val).strip().lower()
        
        if any(m in hour_text for m in FRENCH_MONTHS.keys()) or "total" in hour_text:
            dates.append(pd.NaT)
            continue
            
        hour_text = re.sub(r"[^0-9:]+", ":", hour_text).strip(":")

        if not hour_text:
            dates.append(pd.NaT)
            continue

        if ":" not in hour_text:
            hour_text = f"{hour_text}:00"

        if date_value is None:
            dates.append(pd.NaT)
            continue

        try:
            dates.append(pd.to_datetime(f"{date_value.date()} {hour_text}", errors="coerce"))
        except Exception:
            dates.append(pd.NaT)
    return pd.to_datetime(dates, errors="coerce")


def drop_empty_data_rows(df):
    df = df.copy()
    if "Datetime" in df.columns:
        return df

    if "Date" in df.columns and "Heure" in df.columns:
        mask = (
            df["Date"].astype(str).str.strip().replace({"": pd.NA}).notna()
            & df["Heure"].astype(str).str.strip().replace({"": pd.NA}).notna()
        )
        return df[mask].copy()

    if "Date" in df.columns:
        mask = df["Date"].astype(str).str.strip().replace({"": pd.NA}).notna()
        return df[mask].copy()

    if "Heure" in df.columns:
        mask = df["Heure"].astype(str).str.strip().replace({"": pd.NA}).notna()
        return df[mask].copy()

    return df


@st.cache_data(show_spinner=False)
def parse_datetime(df, default_year=2026):
    df = drop_empty_data_rows(df)
    if "Datetime" in df.columns:
        candidate = pd.to_datetime(df["Datetime"], errors="coerce")
        if candidate.isna().any():
            candidate = pd.to_datetime(df["Datetime"].astype(str).apply(lambda v: normalize_french_date_string(v, default_year)), errors="coerce", dayfirst=True)
        df["Datetime"] = candidate
    elif "Date" in df.columns and "Heure" in df.columns:
        date_strings = df["Date"].astype(str).apply(lambda v: normalize_french_date_string(v, default_year))
        time_strings = df["Heure"].astype(str).apply(normalize_time_string)
        candidate = pd.to_datetime(
            date_strings + " " + time_strings,
            errors="coerce",
            dayfirst=True,
        )
        missing = candidate.isna()
        if missing.any():
            fallback = parse_french_dayhour(df.loc[missing, "Date"], df.loc[missing, "Heure"], default_year)
            candidate.loc[missing] = fallback
        df["Datetime"] = candidate
    elif "Date" in df.columns:
        date_strings = df["Date"].astype(str).apply(lambda v: normalize_french_date_string(v, default_year))
        candidate = pd.to_datetime(date_strings, errors="coerce", dayfirst=True)
        missing = candidate.isna()
        if missing.any():
            fallback = parse_french_dayhour(df.loc[missing, "Date"], pd.Series(["00:00"] * missing.sum()), default_year)
            candidate.loc[missing] = fallback
        df["Datetime"] = candidate
    elif "Heure" in df.columns:
        heure_values = df["Heure"].astype(str).apply(normalize_time_string)
        df["Datetime"] = pd.to_datetime(heure_values, format="%H:%M", errors="coerce")
    else:
        df["Datetime"] = pd.date_range(start=f"{default_year}-01-01 06:00", periods=len(df), freq="1h")

    if df["Datetime"].isna().any():
        raise ValueError("Impossible de convertir certaines lignes en datetime. Vérifiez les colonnes Date/Heure ou Datetime.")
    return df


def validate_required_columns(df):
    if "Volume_Heure" in df.columns:
        required = ["Volume_Heure"]
    else:
        required = ["Volume_Annuel", "Poids_Mois", "Poids_Jour", "Poids_Heure"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(
            f"Colonnes obligatoires manquantes : {', '.join(missing)}. "
            "Votre fichier doit contenir soit Volume_Heure, soit Volume_Annuel, Poids_Mois, Poids_Jour et Poids_Heure."
        )


def validate_row_values(df):
    for index, row in df.iterrows():
        if "Volume_Heure" in df.columns:
            if normalize_number(row.get("Volume_Heure")) is None:
                raise ValueError(f"Volume_Heure invalide ou absent à la ligne {index + 1}.")
        else:
            if normalize_number(row.get("Volume_Annuel")) is None:
                raise ValueError(f"Volume_Annuel invalide ou absent à la ligne {index + 1}.")
            if normalize_weight(row.get("Poids_Mois")) is None:
                raise ValueError(f"Poids_Mois (% mois) invalide ou absent à la ligne {index + 1}.")
            if normalize_weight(row.get("Poids_Jour")) is None:
                raise ValueError(f"Poids_Jour (% jours) invalide ou absent à la ligne {index + 1}.")
            if normalize_weight(row.get("Poids_Heure")) is None:
                raise ValueError(f"Poids_Heure (% heures) invalide ou absent à la ligne {index + 1}.")


def filter_operating_hours(df, start_hour=6, end_hour=21):
    if "Datetime" not in df.columns:
        return df
    return df[(df["Datetime"].dt.hour >= start_hour) & (df["Datetime"].dt.hour <= end_hour)].copy()


# --- FONCTION COMPLÈTEMENT CORRIGÉE ET INDENTÉE SANS ERREUR DE SYNTAXE ---
def parse_special_excel_file(raw_df, calendar_year=2026):
    raw_df = raw_df.astype(str).fillna("")
    param_values = {}
    month_rows = []
    day_rows = []
    hour_rows = []
    section = None

    for row in raw_df.itertuples(index=False):
        cells = [str(x).strip() for x in row]
        if not cells or all(c == "" for c in cells):
            continue
            
        lower = [c.lower() for c in cells]
        row_str = " ".join(lower)

        if "distribution mensuelle" in row_str or ("distribution" in row_str and "mois" in row_str):
            section = None
            continue
        if "distribution journali" in row_str or ("distribution" in row_str and "jour" in row_str):
            section = None
            continue
        if "distribution horaire" in row_str or ("distribution" in row_str and "heure" in row_str):
            section = None
            continue

        if any("mois" in c for c in lower) and any("poids" in c for c in lower):
            section = "month"
            continue
        if any("jour" in c for c in lower) and any("poids" in c for c in lower):
            section = "day"
            continue
        if any("heure" in c for c in lower) and any("poids" in c for c in lower):
            section = "hour"
            continue

        if section == "month":
            if not cells[0] and not cells[1]:
                section = None
                continue
            if cells[0] and cells[1]:
                month_rows.append((cells[0], cells[1]))
            continue
        if section == "day":
            if not cells[0] and not cells[1]:
                section = None
                continue
            if cells[0] and cells[1]:
                day_rows.append((cells[0], cells[1]))
            continue
        if section == "hour":
            if not cells[0] and not cells[1]:
                section = None
                continue
            if cells[0] and cells[1]:
                hour_rows.append((cells[0], cells[1]))
            continue

        # Ces blocs sont maintenant correctement indentés à l'intérieur de la boucle
        if cells[0]:
            key = cells[0].lower().replace("_", "").replace(" ", "")
            if any(key.startswith(x) for x in ["volume", "volumea", "volumeann", "volumeannuel"]):
                param_values["Volume_Annuel"] = cells[1]
                continue
            if key in ["aht", "dmt"]:
                param_values["AHT"] = cells[1]
                continue
            if any(token in key for token in ["joursdan", "joursdans", "daysinmonth", "joursdansmois"]):
                param_values["Jours_Dans_Mois"] = cells[1]
                continue

    if not month_rows or not day_rows or not hour_rows or "Volume_Annuel" not in param_values:
        return None

    volume_annuel = normalize_number(param_values["Volume_Annuel"])
    if volume_annuel is None:
        return None

    expanded_rows = []
    for month, month_weight in month_rows:
        normalized_month_weight = normalize_weight(month_weight)
        if normalized_month_weight is None:
            continue
        for day, day_weight in day_rows:
            normalized_day_weight = normalize_weight(day_weight)
            if normalized_day_weight is None:
                continue
            for hour, hour_weight in hour_rows:
                normalized_hour_weight = normalize_weight(hour_weight)
                if normalized_hour_weight is None:
                    continue
                datetimes = build_datetimes_for_month_day_hour(month, day, hour, calendar_year)
                for dt in datetimes:
                    expanded_rows.append({
                        "Volume_Annuel": volume_annuel,
                        "Poids_Mois": normalized_month_weight,
                        "Poids_Jour": normalized_day_weight,
                        "Poids_Heure": normalized_hour_weight,
                        "Mois": month,
                        "Jour": day,
                        "Heure": hour,
                        "Datetime": dt,
                    })

    if not expanded_rows:
        return None

    return pd.DataFrame(expanded_rows)


def load_input_dataframe(uploaded_file, calendar_year=2026):
    filename = uploaded_file.name.lower()
    if filename.endswith((".xlsx", ".xls")):
        raw_df = pd.read_excel(uploaded_file, header=None, dtype=str)
        parsed = parse_special_excel_file(raw_df, calendar_year)
        if parsed is not None:
            return parsed
        uploaded_file.seek(0)
        return pd.read_excel(uploaded_file)

    raw_df = pd.read_csv(uploaded_file, header=None, dtype=str)
    parsed = parse_special_excel_file(raw_df, calendar_year)
    if parsed is not None:
        return parsed
    uploaded_file.seek(0)
    return pd.read_csv(uploaded_file)


@st.cache_data(show_spinner=False)
def expand_distribution_file(df, calendar_year=2026):
    schema = find_distribution_columns(df)
    if schema is None:
        return None

    volume_col = schema["volume"]
    month_col = schema["month"]
    month_weight_col = schema["month_weight"]
    day_col = schema["day"]
    day_weight_col = schema["day_weight"]
    hour_col = schema["hour"]
    hour_weight_col = schema["hour_weight"]

    volume_annuel = None
    for value in df[volume_col]:
        if normalize_number(value) is not None:
            volume_annuel = normalize_number(value)
            break
    if volume_annuel is None:
        return None

    month_rows = []
    for month, weight in zip(df[month_col], df[month_weight_col]):
        if pd.isna(month) or pd.isna(weight):
            continue
        month_rows.append((str(month).strip(), normalize_weight(weight)))

    day_rows = []
    for day, weight in zip(df[day_col], df[day_weight_col]):
        if pd.isna(day) or pd.isna(weight):
            continue
        day_rows.append((str(day).strip(), normalize_weight(weight)))

    hour_rows = []
    for hour, weight in zip(df[hour_col], df[hour_weight_col]):
        if pd.isna(hour) or pd.isna(weight):
            continue
        hour_rows.append((str(hour).strip(), normalize_weight(weight)))

    if not month_rows or not day_rows or not hour_rows:
        return None

    # Safety limit to prevent memory explosion
    MAX_COMBINATIONS = 10000
    estimated_combinations = len(month_rows) * len(day_rows) * len(hour_rows)
    if estimated_combinations > MAX_COMBINATIONS:
        print(f"⚠️ Trop de combinaisons possibles ({estimated_combinations}). Limité à {MAX_COMBINATIONS}.")
        return None

    rows = []
    for month, month_weight in month_rows:
        for day, day_weight in day_rows:
            for hour, hour_weight in hour_rows:
                rows.append({
                    "Volume_Annuel": volume_annuel,
                    "Poids_Mois": month_weight,
                    "Poids_Jour": day_weight,
                    "Poids_Heure": hour_weight,
                    "Mois": month,
                    "Jour": day,
                    "Heure": hour,
                })

    expanded_rows = []
    MAX_EXPANDED_ROWS = 50000
    for row in rows:
        datetimes = build_datetimes_for_month_day_hour(row["Mois"], row["Jour"], row["Heure"], calendar_year)
        for dt in datetimes:
            if len(expanded_rows) >= MAX_EXPANDED_ROWS:
                print(f"⚠️ Limite de lignes atteinte ({MAX_EXPANDED_ROWS}). Arrêt de l'expansion.")
                break
            expanded_row = row.copy()
            expanded_row["Datetime"] = dt
            expanded_rows.append(expanded_row)
        if len(expanded_rows) >= MAX_EXPANDED_ROWS:
            break

    if not expanded_rows:
        return None

    return pd.DataFrame(expanded_rows)


@st.cache_data(show_spinner=False)
def cached_load_input_dataframe(uploaded_file, calendar_year=2026):
    return load_input_dataframe(uploaded_file, calendar_year)