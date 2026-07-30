import calendar
from datetime import datetime
import pandas as pd

MONTH_NAMES = [
    "Janvier",
    "Février",
    "Mars",
    "Avril",
    "Mai",
    "Juin",
    "Juillet",
    "Août",
    "Septembre",
    "Octobre",
    "Novembre",
    "Décembre",
]

WEEKDAY_NAMES = {
    0: "Lundi",
    1: "Mardi",
    2: "Mercredi",
    3: "Jeudi",
    4: "Vendredi",
    5: "Samedi",
    6: "Dimanche",
}

YEAR_CHOICES = ["Toutes les années"] + [str(y) for y in range(2001, 2071)]


def make_month_calendar_grid(year: int, month_idx: int, start_hour: int = 6, end_hour: int = 21) -> pd.DataFrame:
    hours = list(range(start_hour, end_hour + 1))
    datetimes = [datetime(year, month_idx, day, hour)
                 for day in range(1, calendar.monthrange(year, month_idx)[1] + 1)
                 for hour in hours]
    df = pd.DataFrame({"Datetime": pd.to_datetime(datetimes)})
    df["Date_Seule"] = df["Datetime"].dt.date
    df["Heure_Seule"] = df["Datetime"].dt.hour.astype(str) + "H"
    df["Mois_Seul"] = df["Datetime"].dt.month.apply(lambda m: MONTH_NAMES[m - 1])
    df["Jour_Num"] = df["Datetime"].dt.day.astype(int)
    df["Jour_Nom"] = df["Datetime"].dt.dayofweek.map(WEEKDAY_NAMES)
    df["Month_Num"] = df["Datetime"].dt.month
    df["Day_Num"] = df["Datetime"].dt.day
    df["Hour_Num"] = df["Datetime"].dt.hour
    return df
