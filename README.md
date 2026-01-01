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

