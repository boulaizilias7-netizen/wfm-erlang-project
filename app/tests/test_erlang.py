import sys
import os

# Sécurité pour que Python trouve ton module 'app'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from app.core.erlang_math import calculate_agents_required

def test_validation_erlang_officiel():
    """
    Cas d'école : On teste si pour 40 appels et 180s d'AHT,
    le moteur trouve bien les 11 agents requis par la formule théorique.
    """
    agents_calcules = calculate_agents_required(Volume=40, AHT=180, target_sl=0.80, target_time=20)
    
    print(f"\n[VERIFICATION] Agents calculés : {agents_calcules} (Attendu : 11)")
    assert agents_calcules == 11