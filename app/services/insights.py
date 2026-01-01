"""Insights engine for computing team summaries and match scores"""
from typing import List, Dict, Any
from app.models.team import TeamSummary, TeamRecentMatch


class InsightsEngine:
    """Engine for computing insights from match data"""
    
    @staticmethod
    def summarize(recent_matches: List[Dict[str, Any]], team_id: int) -> TeamSummary:
        """Compute team summary from recent matches"""
        if not recent_matches:
            return TeamSummary(
                wins=0, draws=0, losses=0, points=0,
                gf=0, ga=0, avgGf=0.0, avgGa=0.0,
                bttsRate=0.0, over25Rate=0.0, cleanSheetRate=0.0,
                formString=""
            )
        
        # Validate and filter: ensure all items are dictionaries
        valid_matches = []
        for match in recent_matches:
            if isinstance(match, dict):
                valid_matches.append(match)
            # Skip non-dict items (strings, etc.)
        
        if not valid_matches:
            return TeamSummary(
                wins=0, draws=0, losses=0, points=0,
                gf=0, ga=0, avgGf=0.0, avgGa=0.0,
                bttsRate=0.0, over25Rate=0.0, cleanSheetRate=0.0,
                formString=""
            )
        
        wins = 0
        draws = 0
        losses = 0
        gf = 0
        ga = 0
        btts_count = 0
        over25_count = 0
        clean_sheets = 0
        form_chars = []
        processed_matches = 0
        
        for match in valid_matches:
            # Extract scores
            score = match.get("score", {})
            full_time = score.get("fullTime", {})
            home_score = full_time.get("home", 0)
            away_score = full_time.get("away", 0)
            
            # Determine if this team is home or away
            home_team_id = match.get("homeTeam", {}).get("id")
            away_team_id = match.get("awayTeam", {}).get("id")
            
            # Determine team's score and opponent's score
            if team_id == home_team_id:
                score_for = home_score
                score_against = away_score
            elif team_id == away_team_id:
                score_for = away_score
                score_against = home_score
            else:
                # Team ID doesn't match, skip this match
                continue
            
            processed_matches += 1
            
            gf += score_for
            ga += score_against
            
            # Determine result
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
            
            # Clean sheet: team didn't concede
            if score_against == 0:
                clean_sheets += 1
        
        n = processed_matches if processed_matches > 0 else len(valid_matches)
        points = wins * 3 + draws
        
        return TeamSummary(
            wins=wins,
            draws=draws,
            losses=losses,
            points=points,
            gf=gf,
            ga=ga,
            avgGf=round(gf / n, 2) if n > 0 else 0.0,
            avgGa=round(ga / n, 2) if n > 0 else 0.0,
            bttsRate=round(btts_count / n, 2) if n > 0 else 0.0,
            over25Rate=round(over25_count / n, 2) if n > 0 else 0.0,
            cleanSheetRate=round(clean_sheets / n, 2) if n > 0 else 0.0,
            formString=" ".join(form_chars)
        )
    
    @staticmethod
    def score_match(
        home_summary: TeamSummary, 
        away_summary: TeamSummary,
        last: int
    ) -> Dict[str, float]:
        """Compute match scores for insights"""
        btts_score = (home_summary.bttsRate + away_summary.bttsRate) / 2
        over25_score = (home_summary.over25Rate + away_summary.over25Rate) / 2
        
        # Form mismatch: difference in points normalized by max possible points
        max_points = 3 * last
        if max_points > 0:
            form_mismatch = abs(home_summary.points - away_summary.points) / max_points
        else:
            form_mismatch = 0.0
        
        return {
            "bttsScore": round(btts_score, 2),
            "over25Score": round(over25_score, 2),
            "formMismatchScore": round(form_mismatch, 2)
        }
    
    @staticmethod
    def generate_tags(scores: Dict[str, float]) -> List[str]:
        """Generate tags based on scores"""
        tags = []
        
        if scores.get("bttsScore", 0) >= 0.65:
            tags.append("High BTTS")
        
        if scores.get("over25Score", 0) >= 0.65:
            tags.append("High Goals")
        
        if (scores.get("over25Score", 0) <= 0.35 and 
            scores.get("bttsScore", 0) <= 0.35):
            tags.append("Defensive Match")
        
        if scores.get("formMismatchScore", 0) >= 0.55:
            tags.append("Form Mismatch")
        
        return tags
    
    @staticmethod
    def normalize_fixture(match_data: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize Football-Data.org match to our Fixture model"""
        score_data = match_data.get("score", {})
        full_time = score_data.get("fullTime", {})
        
        return {
            "matchId": match_data.get("id"),
            "utcDate": match_data.get("utcDate"),
            "status": match_data.get("status"),
            "competition": {
                "id": match_data.get("competition", {}).get("code"),
                "name": match_data.get("competition", {}).get("name"),
                "areaName": match_data.get("area", {}).get("name", "England")
            },
            "homeTeam": {
                "id": match_data.get("homeTeam", {}).get("id"),
                "name": match_data.get("homeTeam", {}).get("name")
            },
            "awayTeam": {
                "id": match_data.get("awayTeam", {}).get("id"),
                "name": match_data.get("awayTeam", {}).get("name")
            },
            "score": {
                "home": full_time.get("home"),
                "away": full_time.get("away")
            }
        }
    
    @staticmethod
    def normalize_team_recent_match(
        match_data: Dict[str, Any], 
        team_id: int
    ) -> Dict[str, Any]:
        """Normalize team recent match"""
        score = match_data.get("score", {})
        full_time = score.get("fullTime", {})
        home_score = full_time.get("home", 0)
        away_score = full_time.get("away", 0)
        
        home_team_id = match_data.get("homeTeam", {}).get("id")
        away_team_id = match_data.get("awayTeam", {}).get("id")
        
        # Determine if team is home or away
        if team_id == home_team_id:
            home_away = "HOME"
            score_for = home_score
            score_against = away_score
            opponent_name = match_data.get("awayTeam", {}).get("name", "Unknown")
        else:
            home_away = "AWAY"
            score_for = away_score
            score_against = home_score
            opponent_name = match_data.get("homeTeam", {}).get("name", "Unknown")
        
        # Determine result
        if score_for > score_against:
            result = "W"
        elif score_for < score_against:
            result = "L"
        else:
            result = "D"
        
        # Extract date
        utc_date = match_data.get("utcDate", "")
        date_str = utc_date[:10] if utc_date else ""
        
        return {
            "date": date_str,
            "opponentName": opponent_name,
            "homeAway": home_away,
            "scoreFor": score_for,
            "scoreAgainst": score_against,
            "result": result
        }


# Global insights engine instance
insights_engine = InsightsEngine()

