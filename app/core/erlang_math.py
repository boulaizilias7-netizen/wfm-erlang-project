import math

def calculate_erlang_c(Traffic, Agents_Bruts):
    """
    Calcule la probabilité qu'un appel soit mis en attente (Formule Erlang C).
    Basé sur les colonnes 'Traffic' et 'Agents_Bruts' de l'image_fa2b46.png.
    """
    if Traffic >= Agents_Bruts:
        return 1.0
        
    numerator = (Traffic ** Agents_Bruts) / math.factorial(Agents_Bruts) * (Agents_Bruts / (Agents_Bruts - Traffic))
    denominator = sum((Traffic ** k) / math.factorial(k) for k in range(Agents_Bruts)) + numerator
    
    return numerator / denominator


def calculate_agents_required(Volume, AHT, target_sl=0.80, target_time=20):
    """
    Détermine le nombre d'Agents_Bruts requis pour un intervalle de 15 minutes.
    Respecte les types et descriptions définis dans l'image_fa2b46.png.
    """
    if Volume == 0:
        return 0

    # 1. Traffic (float) : Charge de travail brute en Erlangs
    Traffic = (Volume * AHT) / 900
    
    # 2. Agents_Bruts (int) : Point de départ de la simulation (sans shrinkage)
    Agents_Bruts = max(1, math.ceil(Traffic))
    
    while True:
        pw = calculate_erlang_c(Traffic, Agents_Bruts)
        
        # 3. SLA_Prevu (float) : Le Service Level théorique avec ces Agents_Bruts
        SLA_Prevu = 1 - pw * math.exp(-(Agents_Bruts - Traffic) * (target_time / AHT))
        
        # Si le niveau de service simulé dépasse notre objectif, on a trouvé nos Agents_Bruts !
        if SLA_Prevu >= target_sl:
            return Agents_Bruts
            
        Agents_Bruts += 1