"""Database repository functions for ingestion"""
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy import select, and_, or_, func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Competition, Team, Match, TeamFormSnapshot

logger = logging.getLogger(__name__)


async def upsert_competition(
    session: AsyncSession,
    code: str,
    name: str,
    area_name: str,
) -> Competition:
    """Upsert a competition into the database"""
    stmt = insert(Competition).values(
        code=code,
        name=name,
        area_name=area_name,
    ).on_conflict_do_update(
        index_elements=[Competition.code],
        set_={
            "name": name,
            "area_name": area_name,
        }
    )
    await session.execute(stmt)
    await session.commit()
    
    result = await session.execute(
        select(Competition).where(Competition.code == code)
    )
    return result.scalar_one()


async def upsert_team(
    session: AsyncSession,
    team_id: int,
    name: str,
    short_name: Optional[str] = None,
    tla: Optional[str] = None,
    crest_url: Optional[str] = None,
) -> Team:
    """Upsert a team into the database"""
    stmt = insert(Team).values(
        id=team_id,
        name=name,
        short_name=short_name,
        tla=tla,
        crest_url=crest_url,
    ).on_conflict_do_update(
        index_elements=[Team.id],
        set_={
            "name": name,
            "short_name": short_name,
            "tla": tla,
            "crest_url": crest_url,
        }
    )
    await session.execute(stmt)
    return Team(id=team_id, name=name, short_name=short_name, tla=tla, crest_url=crest_url)


async def upsert_teams_batch(
    session: AsyncSession,
    teams_data: List[Dict[str, Any]],
) -> int:
    """Batch upsert teams"""
    if not teams_data:
        return 0
    
    for team_data in teams_data:
        await upsert_team(
            session,
            team_id=team_data["id"],
            name=team_data["name"],
            short_name=team_data.get("shortName"),
            tla=team_data.get("tla"),
            crest_url=team_data.get("crest"),
        )
    
    await session.commit()
    return len(teams_data)


async def upsert_match(
    session: AsyncSession,
    match_id: int,
    competition_code: str,
    utc_date: datetime,
    status: str,
    matchday: Optional[int],
    home_team_id: int,
    away_team_id: int,
    home_score_ft: Optional[int],
    away_score_ft: Optional[int],
) -> Match:
    """Upsert a match into the database"""
    stmt = insert(Match).values(
        id=match_id,
        competition_code=competition_code,
        utc_date=utc_date,
        status=status,
        matchday=matchday,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        home_score_ft=home_score_ft,
        away_score_ft=away_score_ft,
        last_seen_at=func.now(),
    ).on_conflict_do_update(
        index_elements=[Match.id],
        set_={
            "utc_date": utc_date,
            "status": status,
            "matchday": matchday,
            "home_score_ft": home_score_ft,
            "away_score_ft": away_score_ft,
            "last_seen_at": func.now(),
        }
    )
    await session.execute(stmt)
    return Match(
        id=match_id,
        competition_code=competition_code,
        utc_date=utc_date,
        status=status,
        matchday=matchday,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        home_score_ft=home_score_ft,
        away_score_ft=away_score_ft,
    )


async def upsert_matches_batch(
    session: AsyncSession,
    matches_data: List[Dict[str, Any]],
    competition_code: str,
) -> int:
    """
    Batch upsert matches and their teams.
    
    Also extracts and upserts team information from match data.
    """
    if not matches_data:
        return 0
    
    count = 0
    for match_data in matches_data:
        # Extract team info and upsert
        home_team = match_data.get("homeTeam", {})
        away_team = match_data.get("awayTeam", {})
        
        if home_team.get("id"):
            await upsert_team(
                session,
                team_id=home_team["id"],
                name=home_team.get("name", "Unknown"),
                short_name=home_team.get("shortName"),
                tla=home_team.get("tla"),
                crest_url=home_team.get("crest"),
            )
        
        if away_team.get("id"):
            await upsert_team(
                session,
                team_id=away_team["id"],
                name=away_team.get("name", "Unknown"),
                short_name=away_team.get("shortName"),
                tla=away_team.get("tla"),
                crest_url=away_team.get("crest"),
            )
        
        # Parse date
        utc_date_str = match_data.get("utcDate", "")
        try:
            utc_date = datetime.fromisoformat(utc_date_str.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            logger.warning(f"Invalid date for match {match_data.get('id')}: {utc_date_str}")
            continue
        
        # Extract scores
        score = match_data.get("score", {})
        full_time = score.get("fullTime", {})
        home_score = full_time.get("home")
        away_score = full_time.get("away")
        
        await upsert_match(
            session,
            match_id=match_data["id"],
            competition_code=competition_code,
            utc_date=utc_date,
            status=match_data.get("status", "UNKNOWN"),
            matchday=match_data.get("matchday"),
            home_team_id=home_team["id"],
            away_team_id=away_team["id"],
            home_score_ft=home_score,
            away_score_ft=away_score,
        )
        count += 1
    
    await session.commit()
    return count


async def get_team_recent_finished_matches(
    session: AsyncSession,
    team_id: int,
    limit: int = 5,
    before_date: Optional[datetime] = None,
) -> List[Match]:
    """
    Get a team's most recent finished matches from the database.
    
    Args:
        session: Database session
        team_id: Team ID
        limit: Maximum number of matches to return
        before_date: Only include matches before this date (exclusive)
    
    Returns:
        List of Match objects, ordered by utc_date descending
    """
    conditions = [
        or_(
            Match.home_team_id == team_id,
            Match.away_team_id == team_id,
        ),
        Match.status == "FINISHED",
    ]
    
    if before_date:
        conditions.append(Match.utc_date < before_date)
    
    query = (
        select(Match)
        .options(
            selectinload(Match.home_team),
            selectinload(Match.away_team),
        )
        .where(and_(*conditions))
        .order_by(Match.utc_date.desc())
        .limit(limit)
    )
    
    result = await session.execute(query)
    return list(result.scalars().all())


async def get_teams_in_date_range(
    session: AsyncSession,
    competition_code: str,
    date_from: date,
    date_to: date,
) -> List[int]:
    """Get unique team IDs involved in matches within a date range"""
    query = (
        select(Match.home_team_id, Match.away_team_id)
        .where(
            and_(
                Match.competition_code == competition_code,
                func.date(Match.utc_date) >= date_from,
                func.date(Match.utc_date) <= date_to,
            )
        )
    )
    
    result = await session.execute(query)
    rows = result.all()
    
    team_ids = set()
    for row in rows:
        team_ids.add(row[0])
        team_ids.add(row[1])
    
    return list(team_ids)


async def upsert_team_form_snapshot(
    session: AsyncSession,
    team_id: int,
    as_of_date: date,
    last_n: int,
    wins: int,
    draws: int,
    losses: int,
    points: int,
    gf: int,
    ga: int,
    avg_gf: float,
    avg_ga: float,
    btts_rate: float,
    over25_rate: float,
    clean_sheet_rate: float,
    form_string: str,
) -> TeamFormSnapshot:
    """Upsert a team form snapshot"""
    stmt = insert(TeamFormSnapshot).values(
        team_id=team_id,
        as_of_date=as_of_date,
        last_n=last_n,
        wins=wins,
        draws=draws,
        losses=losses,
        points=points,
        gf=gf,
        ga=ga,
        avg_gf=avg_gf,
        avg_ga=avg_ga,
        btts_rate=btts_rate,
        over25_rate=over25_rate,
        clean_sheet_rate=clean_sheet_rate,
        form_string=form_string,
    ).on_conflict_do_update(
        index_elements=[TeamFormSnapshot.team_id, TeamFormSnapshot.as_of_date, TeamFormSnapshot.last_n],
        set_={
            "wins": wins,
            "draws": draws,
            "losses": losses,
            "points": points,
            "gf": gf,
            "ga": ga,
            "avg_gf": avg_gf,
            "avg_ga": avg_ga,
            "btts_rate": btts_rate,
            "over25_rate": over25_rate,
            "clean_sheet_rate": clean_sheet_rate,
            "form_string": form_string,
        }
    )
    await session.execute(stmt)
    return TeamFormSnapshot(
        team_id=team_id,
        as_of_date=as_of_date,
        last_n=last_n,
        wins=wins,
        draws=draws,
        losses=losses,
        points=points,
        gf=gf,
        ga=ga,
        avg_gf=avg_gf,
        avg_ga=avg_ga,
        btts_rate=btts_rate,
        over25_rate=over25_rate,
        clean_sheet_rate=clean_sheet_rate,
        form_string=form_string,
    )


async def get_team_form_snapshot(
    session: AsyncSession,
    team_id: int,
    as_of_date: date,
    last_n: int,
) -> Optional[TeamFormSnapshot]:
    """Get a team's form snapshot for a specific date and last_n"""
    query = select(TeamFormSnapshot).where(
        and_(
            TeamFormSnapshot.team_id == team_id,
            TeamFormSnapshot.as_of_date == as_of_date,
            TeamFormSnapshot.last_n == last_n,
        )
    )
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def get_matches_for_date(
    session: AsyncSession,
    competition_code: str,
    target_date: date,
    statuses: Optional[List[str]] = None,
) -> List[Match]:
    """Get matches for a specific date"""
    conditions = [
        Match.competition_code == competition_code,
        func.date(Match.utc_date) == target_date,
    ]
    
    if statuses:
        conditions.append(Match.status.in_(statuses))
    
    query = (
        select(Match)
        .where(and_(*conditions))
        .order_by(Match.utc_date.asc())
    )
    
    result = await session.execute(query)
    return list(result.scalars().all())


async def get_upcoming_matches(
    session: AsyncSession,
    competition_code: str,
    date_from: date,
    date_to: date,
    statuses: Optional[List[str]] = None,
) -> List[Match]:
    """Get upcoming matches within a date range"""
    if statuses is None:
        statuses = ["SCHEDULED", "TIMED"]
    
    query = (
        select(Match)
        .where(
            and_(
                Match.competition_code == competition_code,
                func.date(Match.utc_date) >= date_from,
                func.date(Match.utc_date) <= date_to,
                Match.status.in_(statuses),
            )
        )
        .order_by(Match.utc_date.asc())
    )
    
    result = await session.execute(query)
    return list(result.scalars().all())


async def get_match_by_id(
    session: AsyncSession,
    match_id: int,
) -> Optional[Match]:
    """Get a match by ID with team relationships loaded"""
    from sqlalchemy.orm import selectinload
    
    query = (
        select(Match)
        .options(
            selectinload(Match.home_team),
            selectinload(Match.away_team),
            selectinload(Match.competition),
        )
        .where(Match.id == match_id)
    )
    
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def get_team_by_id(
    session: AsyncSession,
    team_id: int,
) -> Optional[Team]:
    """Get a team by ID"""
    query = select(Team).where(Team.id == team_id)
    result = await session.execute(query)
    return result.scalar_one_or_none()
