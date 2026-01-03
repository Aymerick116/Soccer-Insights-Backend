# Soccer Insights API Backend

FastAPI backend for Soccer Insights Dashboard using Football-Data.org API v4.

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Create `.env` file:**
   ```bash
   cp .env.example .env
   ```
   
   Then edit `.env` and add your Football-Data.org API token:
   ```
   FOOTBALL_DATA_API_TOKEN=your_api_token_here
   ```
   
   Get your free API token from: https://www.football-data.org/

3. **Run the server:**
   ```bash
   uvicorn app.main:app --reload
   ```

The API will be available at `http://localhost:8000`

## API Endpoints

### 1. Health Check
```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "ok": true,
  "timestamp": "2024-01-15T10:30:00.000000",
  "provider": "football-data.org",
  "providerOk": true
}
```

### 2. Get Competitions
```bash
curl http://localhost:8000/api/competitions
```

Response:
```json
[
  {
    "id": "PL",
    "name": "Premier League",
    "areaName": "England"
  }
]
```

### 3. Get Dashboard Insights
```bash
curl "http://localhost:8000/api/dashboard?date=2024-01-15&last=5"
```

Parameters:
- `date` (required): Date in YYYY-MM-DD format
- `last` (optional, default=5): Number of recent matches to analyze (1-10)

Response includes:
- `spotlight`: Array of insight cards (3-6 fixtures with computed insights)
- `rankings`: Top 5 fixtures by high goals, high BTTS, and form mismatch
- `fixturesTable`: All fixtures for the date with quick tags

### 4. Get Match Preview
```bash
curl "http://localhost:8000/api/matches/123456/preview?last=5"
```

Parameters:
- `match_id` (path): Match ID from Football-Data.org
- `last` (optional, default=5): Number of recent matches to analyze (1-10)

Response includes:
- Match details
- Tags and scores
- "Why" bullets explaining insights
- Home and away team summaries and recent matches

### 5. Get Team Insights
```bash
curl "http://localhost:8000/api/teams/57/insights?last=10"
```

Parameters:
- `team_id` (path): Team ID from Football-Data.org
- `last` (optional, default=10): Number of recent matches to analyze (1-20)

Response includes:
- Team information
- Form string (e.g., "W W D L W")
- Summary statistics
- Recent matches list

### 6. Get Upcoming Matches
```bash
curl "http://localhost:8000/api/upcoming?range=weekend&last=5"
```

Parameters:
- `range` (optional, default="today"): Date range filter
  - `today`: Today's matches
  - `tomorrow`: Tomorrow's matches
  - `weekend`: Next Saturday through Sunday (or current weekend if today is Sat/Sun)
  - `next7`: Next 7 days including today
- `last` (optional, default=5): Number of recent matches to analyze per team (1-10)

Response:
```json
{
  "dateFrom": "2024-01-20",
  "dateTo": "2024-01-21",
  "range": "weekend",
  "fixtures": [
    {
      "matchId": 123456,
      "utcDate": "2024-01-20T15:00:00Z",
      "status": "SCHEDULED",
      "competition": { "id": "PL", "name": "Premier League", "areaName": "England" },
      "homeTeam": { "id": 57, "name": "Arsenal FC" },
      "awayTeam": { "id": 65, "name": "Manchester City FC" },
      "score": { "home": null, "away": null }
    }
  ],
  "spotlight": [
    {
      "fixture": { ... },
      "homeSummary": { "wins": 3, "draws": 1, "losses": 1, ... },
      "awaySummary": { ... },
      "scores": { "bttsScore": 0.7, "over25Score": 0.8, "formMismatchScore": 0.2 },
      "tags": ["High Goals", "High BTTS"]
    }
  ]
}
```

Notes:
- Only returns Premier League matches with status `SCHEDULED` or `TIMED`
- Fixtures are sorted by kickoff time (ascending)
- Spotlight insights are computed for only the first 6 matches (rate-limit safe)
- Date calculations use America/New_York timezone

## API Documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Features

- **Real-time data** from Football-Data.org API v4
- **Rate limit handling**: Returns 503 when rate limited
- **Aggressive caching**: TTL-based in-memory cache
- **Insights engine**: Computes BTTS, Over 2.5, form mismatch scores
- **Smart fixture selection**: Limits insights computation to 6 fixtures to respect rate limits

## Caching Strategy

- Fixtures per day: 300s TTL
- Team recent matches: 1800s TTL
- Dashboard response: 300s TTL
- Match preview: 1800s TTL
- Team insights: 1800s TTL
- Team details: 86400s TTL (24h)

## Error Handling

- **429 Rate Limit**: Returns HTTP 503 with message "Rate limit hit. Please retry shortly."
- **Timeout**: Returns HTTP 504 for request timeouts
- **Missing Token**: Raises clear error at startup

