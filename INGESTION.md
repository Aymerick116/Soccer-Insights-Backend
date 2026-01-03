# Soccer Insights API - Ingestion Pipeline

This document describes the data ingestion pipeline that replaces live API calls with a PostgreSQL-backed system.

## Architecture Overview

```
┌─────────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Football-Data.org  │────▶│  Ingestion       │────▶│   PostgreSQL    │
│  API (v4)           │     │  Service         │     │   Database      │
└─────────────────────┘     └──────────────────┘     └─────────────────┘
                                                              │
                                                              ▼
                                                     ┌─────────────────┐
                                                     │   FastAPI       │
                                                     │   Endpoints     │
                                                     └─────────────────┘
```

## Quick Start

### 1. Start PostgreSQL

```bash
docker-compose up -d
```

This starts a Postgres container with:
- Database: `soccer_insights`
- User: `soccer`
- Password: `soccer_pass`
- Port: `5432`

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run Migrations

```bash
alembic upgrade head
```

### 4. Configure Environment

Create a `.env` file:

```env
FOOTBALL_DATA_API_TOKEN=your_api_token_here

# Optional: Override database settings
# POSTGRES_HOST=localhost
# POSTGRES_PORT=5432
# POSTGRES_DB=soccer_insights
# POSTGRES_USER=soccer
# POSTGRES_PASSWORD=soccer_pass
```

### 5. Run Initial Ingestion

```bash
python -m app.ingest.run --mode=once
```

### 6. Start the API Server

```bash
uvicorn app.main:app --reload
```

## Commands Reference

### Ingestion Commands

#### Run Once
```bash
python -m app.ingest.run --mode=once
```

#### Run Scheduled (Local/Dev)
```bash
python -m app.ingest.run --mode=scheduled --interval=30
```
Runs ingestion every 30 minutes using APScheduler.

#### Backfill Historical Data
```bash
python -m app.ingest.backfill --competition=PL --season=2024
```
Backfills all matches for the 2024/25 season.

### Database Commands

#### Run Migrations
```bash
alembic upgrade head
```

#### Create New Migration
```bash
alembic revision --autogenerate -m "description"
```

#### Downgrade Migration
```bash
alembic downgrade -1
```

#### Reset Database
```bash
alembic downgrade base
alembic upgrade head
```

### Docker Commands

#### Start Postgres
```bash
docker-compose up -d
```

#### Stop Postgres
```bash
docker-compose down
```

#### Stop and Remove Data
```bash
docker-compose down -v
```

#### View Logs
```bash
docker-compose logs -f postgres
```

## Database Schema

### Tables

#### `competitions`
| Column | Type | Description |
|--------|------|-------------|
| code | VARCHAR(10) PK | Competition code (e.g., "PL") |
| name | VARCHAR(100) | Full name |
| area_name | VARCHAR(100) | Country/area |

#### `teams`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Football-Data team ID |
| name | VARCHAR(100) | Team name |
| short_name | VARCHAR(50) | Short name |
| tla | VARCHAR(10) | Three-letter abbreviation |
| crest_url | TEXT | Team crest URL |

#### `matches`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Football-Data match ID |
| competition_code | VARCHAR(10) FK | Competition |
| utc_date | TIMESTAMP TZ | Kickoff time |
| status | VARCHAR(20) | SCHEDULED, TIMED, FINISHED, etc. |
| matchday | INTEGER | Matchday number |
| home_team_id | INTEGER FK | Home team |
| away_team_id | INTEGER FK | Away team |
| home_score_ft | INTEGER | Home score (full time) |
| away_score_ft | INTEGER | Away score (full time) |
| last_seen_at | TIMESTAMP TZ | Last ingestion timestamp |

#### `team_form_snapshots`
| Column | Type | Description |
|--------|------|-------------|
| team_id | INTEGER PK | Team ID |
| as_of_date | DATE PK | Snapshot date (NY timezone) |
| last_n | INTEGER PK | Number of matches analyzed |
| wins, draws, losses | INTEGER | Record |
| points | INTEGER | Points |
| gf, ga | INTEGER | Goals for/against |
| avg_gf, avg_ga | FLOAT | Average goals |
| btts_rate | FLOAT | Both teams to score rate |
| over25_rate | FLOAT | Over 2.5 goals rate |
| clean_sheet_rate | FLOAT | Clean sheet rate |
| form_string | VARCHAR(50) | "W W D L W" |

## Ingestion Logic

### What Gets Ingested

1. **Competition**: Premier League (PL) metadata
2. **Upcoming Matches**: Today → +14 days (SCHEDULED, TIMED)
3. **Finished Matches**: -14 days → yesterday (for score updates)
4. **Team Form Snapshots**: Computed from finished matches in DB

### Rate Limit Safety

- **Max 8 requests/minute** (leaves 2 req/min headroom)
- **Sliding window rate limiter** with automatic waiting
- **Exponential backoff on 429**: 2s, 4s, 8s, 16s, 32s
- **Respects Retry-After header** when provided

### Scheduling

#### Local/Dev (APScheduler)
```bash
python -m app.ingest.run --mode=scheduled --interval=30
```

#### Production (Cron)
Add to crontab:
```cron
# Run every 30 minutes
*/30 * * * * cd /path/to/backend && /path/to/venv/bin/python -m app.ingest.run --mode=once
```

#### Production (Systemd Timer)
Create `/etc/systemd/system/soccer-ingest.service`:
```ini
[Unit]
Description=Soccer Insights Ingestion
After=network.target

[Service]
Type=oneshot
WorkingDirectory=/path/to/backend
ExecStart=/path/to/venv/bin/python -m app.ingest.run --mode=once
User=www-data
```

Create `/etc/systemd/system/soccer-ingest.timer`:
```ini
[Unit]
Description=Run soccer ingestion every 30 minutes

[Timer]
OnCalendar=*:0/30
Persistent=true

[Install]
WantedBy=timers.target
```

Enable:
```bash
sudo systemctl enable soccer-ingest.timer
sudo systemctl start soccer-ingest.timer
```

## API Endpoints (DB-Backed)

All endpoints now read from PostgreSQL instead of making live API calls.

### GET /api/dashboard?date=YYYY-MM-DD&last=5
Dashboard insights for a specific date.

### GET /api/upcoming?range=today|tomorrow|weekend|next7&last=5
Upcoming matches with spotlight insights.

### GET /api/matches/{match_id}/preview?last=5
Match preview with insights.

### GET /api/teams/{team_id}/insights?last=10
Team insights and recent matches.

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `FOOTBALL_DATA_API_TOKEN` | (required) | API token |
| `POSTGRES_HOST` | localhost | Database host |
| `POSTGRES_PORT` | 5432 | Database port |
| `POSTGRES_DB` | soccer_insights | Database name |
| `POSTGRES_USER` | soccer | Database user |
| `POSTGRES_PASSWORD` | soccer_pass | Database password |
| `DB_ECHO` | false | Log SQL queries |
| `INGESTION_MAX_REQUESTS_PER_MINUTE` | 8 | Rate limit |
| `INGESTION_BACKOFF_BASE` | 2.0 | Backoff base (seconds) |
| `INGESTION_MAX_RETRIES` | 5 | Max retry attempts |
| `INGESTION_DAYS_AHEAD` | 14 | Days to fetch ahead |
| `INGESTION_DAYS_BACK` | 14 | Days to fetch back |
| `DEFAULT_FORM_LAST_N` | 5 | Default matches for form |
| `TIMEZONE` | America/New_York | Timezone for dates |

## TODOs / Future Work

- [ ] Multi-competition support (beyond PL)
- [ ] Season management and archival
- [ ] More granular backfill options
- [ ] Health check for ingestion status
- [ ] Metrics/monitoring integration
- [ ] Redis caching layer for hot data
- [ ] Webhook notifications for ingestion status
