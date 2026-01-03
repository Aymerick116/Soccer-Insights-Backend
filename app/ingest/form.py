"""Team form computation from database matches"""
import logging
from typing import List, Dict, Any
from datetime import date

from app.db.models import Match, TeamFormSnapshot

logger = logging.getLogger(__name__)


def compute_team_form(
    matches: List[Match],
    team_id: int,
    last_n: int,
) -> Dict[str, Any]:
    """
    Compute team form statistics from a list of finished matches.
    
    Args:
        matches: List of Match objects (should be ordered by utc_date desc)
        team_id: The team ID to compute form for
        last_n: Number of matches to consider
    
    Returns:
        Dictionary with form statistics
    """
    # Limit to last_n matches
    recent_matches = matches[:last_n]
    
    if not recent_matches:
        return {
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "points": 0,
            "gf": 0,
            "ga": 0,
            "avg_gf": 0.0,
            "avg_ga": 0.0,
            "btts_rate": 0.0,
            "over25_rate": 0.0,
            "clean_sheet_rate": 0.0,
            "form_string": "",
        }
    
    wins = 0
    draws = 0
    losses = 0
    gf = 0  # Goals for
    ga = 0  # Goals against
    btts_count = 0
    over25_count = 0
    clean_sheets = 0
    form_chars = []
    
    for match in recent_matches:
        home_score = match.home_score_ft or 0
        away_score = match.away_score_ft or 0
        
        # Determine team's perspective
        if match.home_team_id == team_id:
            score_for = home_score
            score_against = away_score
        elif match.away_team_id == team_id:
            score_for = away_score
            score_against = home_score
        else:
            # Team not in this match (shouldn't happen)
            continue
        
        gf += score_for
        ga += score_against
        
        # Result
        if score_for > score_against:
            wins += 1
            form_chars.append("W")
        elif score_for < score_against:
            losses += 1
            form_chars.append("L")
        else:
            draws += 1
            form_chars.append("D")
        
        # BTTS: both teams scored
        if home_score > 0 and away_score > 0:
            btts_count += 1
        
        # Over 2.5: total goals >= 3
        if (home_score + away_score) >= 3:
            over25_count += 1
        
        # Clean sheet
        if score_against == 0:
            clean_sheets += 1
    
    n = len(recent_matches)
    points = wins * 3 + draws
    
    return {
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "points": points,
        "gf": gf,
        "ga": ga,
        "avg_gf": round(gf / n, 2) if n > 0 else 0.0,
        "avg_ga": round(ga / n, 2) if n > 0 else 0.0,
        "btts_rate": round(btts_count / n, 2) if n > 0 else 0.0,
        "over25_rate": round(over25_count / n, 2) if n > 0 else 0.0,
        "clean_sheet_rate": round(clean_sheets / n, 2) if n > 0 else 0.0,
        "form_string": " ".join(form_chars),
    }


def form_dict_to_snapshot_kwargs(
    form_data: Dict[str, Any],
    team_id: int,
    as_of_date: date,
    last_n: int,
) -> Dict[str, Any]:
    """Convert form data dict to TeamFormSnapshot constructor kwargs"""
    return {
        "team_id": team_id,
        "as_of_date": as_of_date,
        "last_n": last_n,
        **form_data,
    }
