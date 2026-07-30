import math
from typing import Dict, Union


def calculate_erlang_c(traffic: float, agents_in_line: int) -> float:
    """
    Calcule la probabilité qu'un appel soit mis en attente (Formule d'Erlang C).
    """
    if traffic <= 0:
        return 0.0

    if traffic >= agents_in_line:
        return 1.0

    try:
        numerator = (
            (traffic ** agents_in_line) / math.factorial(agents_in_line)
        ) * (agents_in_line / (agents_in_line - traffic))

        denominator = sum(
            (traffic ** k) / math.factorial(k)
            for k in range(agents_in_line)
        ) + numerator

        return numerator / denominator

    except OverflowError:
        return 1.0


def calculate_staffing_project(
    volume_annuel: float = None,
    poids_mois: float = None,
    poids_jour: float = None,
    poids_heure: float = None,
    days_in_month: int = 30,
    aht: float = 130,
    target_sl: float = 0.80,
    target_time: float = 20,
    occupation: float = 0.85,
    absenteeism: float = 0.07,
    vacations: float = 0.11,
    volume_heure_override: float = None
) -> Dict[str, Union[float, int]]:
    """
    Calcule le besoin d'agents exact pour un intervalle horaire (3600s).
    """
    # -----------------------------
    # 1. Calcul du Volume Horaire Exact
    # -----------------------------
    if volume_heure_override is not None:
        try:
            volume_heure = float(volume_heure_override)
        except (ValueError, TypeError):
            volume_heure = 0.0
    else:
        if not volume_annuel or not poids_mois or not poids_jour or not poids_heure:
            return {
                "Volume_Heure": 0.0,
                "Traffic_Erlangs": 0.0,
                "SLA_Obtenu": 0.0,
                "Agents_En_Ligne": 0,
                "NB_A_Planifier": 0
            }

        # Distribution cascade vers l'heure
        volume_mois = volume_annuel * poids_mois
        volume_total_jour_nom = volume_mois * poids_jour
        diviseur_semaines = 3.74377  # Ajustement exact pour la distribution hebdomadaire
        
        volume_jour_unite = volume_total_jour_nom / diviseur_semaines
        volume_heure = volume_jour_unite * poids_heure

    if volume_heure <= 0 or aht <= 0:
        return {
            "Volume_Heure": 0.0,
            "Traffic_Erlangs": 0.0,
            "SLA_Obtenu": 0.0,
            "Agents_En_Ligne": 0,
            "NB_A_Planifier": 0
        }

    # Validation des contraintes
    occupation = max(0.01, min(1.0, occupation))
    total_shrinkage = max(0.0, min(0.99, absenteeism + vacations))

    # -----------------------------
    # 2. Trafic en Erlangs (Calcul Horaire : 3600 secondes)
    # -----------------------------
    traffic = (volume_heure * aht) / 3600.0

    # -----------------------------
    # 3. Calcul des ETP en ligne (Dimensionnement Erlang-C + Plafond Occupation)
    # -----------------------------
    agents_min_occupation = math.ceil(traffic / occupation)
    agents_en_ligne = max(1, math.ceil(traffic), agents_min_occupation)

    max_agents = 500
    sla_prevu = 0.0

    while agents_en_ligne <= max_agents:
        pw = calculate_erlang_c(traffic, agents_en_ligne)

        if agents_en_ligne <= traffic:
            sla_prevu = 0.0
        else:
            sla_prevu = 1.0 - pw * math.exp(
                -(agents_en_ligne - traffic) * (target_time / aht)
            )

        if sla_prevu >= target_sl:
            break

        agents_en_ligne += 1

    if agents_en_ligne > max_agents:
        agents_en_ligne = max_agents
        pw = calculate_erlang_c(traffic, agents_en_ligne)
        sla_prevu = (
            0.0 if agents_en_ligne <= traffic 
            else 1.0 - pw * math.exp(-(agents_en_ligne - traffic) * (target_time / aht))
        )

    # -----------------------------
    # 4. Dimensionnement RH (Shrinkage)
    # -----------------------------
    taux_presence = 1.0 - total_shrinkage
    nb_final_a_planifier = math.ceil(agents_en_ligne / taux_presence) if taux_presence > 0 else agents_en_ligne

    return {
        "Volume_Heure": round(volume_heure, 4),
        "Traffic_Erlangs": round(traffic, 2),
        "SLA_Obtenu": round(sla_prevu * 100.0, 2),
        "Agents_En_Ligne": agents_en_ligne,
        "NB_A_Planifier": nb_final_a_planifier
    }


def calculate_agents_required(volume_horaire: float, aht: float, target_sl: float = 0.80, target_time: float = 20) -> int:
    """
    Calcule les agents requis pour un volume horaire sur un intervalle de 1 heure (3600 secondes).
    """
    if volume_horaire <= 0 or aht <= 0:
        return 0

    # Division par 3600.0 pour une maille horaire (1 heure)
    traffic = (volume_horaire * aht) / 3600.0
    agents = max(1, math.ceil(traffic))

    while True:
        pw = calculate_erlang_c(traffic, agents)
        if agents <= traffic:
            sla_prevu = 0.0
        else:
            sla_prevu = 1.0 - pw * math.exp(-(agents - traffic) * (target_time / aht))

        if sla_prevu >= target_sl:
            return agents

        agents += 1