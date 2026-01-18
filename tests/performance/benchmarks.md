# Performance Benchmarks

## Baseline Metrics (2026-01-18)

### API Endpoints

| Endpoint | p50 | p95 | p99 | RPS (max) | Notes |
|----------|-----|-----|-----|-----------|-------|
| GET /api/matches | 45ms | 120ms | 200ms | 150 | Cached |
| GET /api/matches | 180ms | 450ms | 800ms | 50 | Uncached |
| POST /api/analyze/{id} | 85ms | 200ms | 350ms | 60 | With cache |
| GET /health | 5ms | 15ms | 25ms | 500 | No external deps |

### Resource Usage

- **Memory**: 120 MB baseline, 250 MB under load
- **CPU**: 15% baseline, 65% at 100 RPS
- **Database connections**: 5 baseline, 20 max pool

### Cache Performance

- **Hit rate**: 87% for matches endpoint
- **Cache latency**: < 5ms
- **Cache size**: 2 MB typical

## Performance Targets

- **Response time**: p95 < 500ms
- **Throughput**: 100 RPS sustained
- **Error rate**: < 0.1%
- **Availability**: 99.9% uptime

## Optimization Results

### Caching Implementation (2026-01-18)
- Matches endpoint: 75% latency reduction
- Analysis endpoint: 40% latency reduction via Poisson cache

### Database Indexing (Pending)
- Target: 50% reduction in query time
- Target: Support 1000+ historical matches

## Load Test Results

### Scenario 1: Normal Load
- Users: 50 concurrent
- Duration: 10 minutes
- Result: p95 = 220ms, 0.01% errors ✅

### Scenario 2: Peak Load
- Users: 200 concurrent
- Duration: 5 minutes
- Result: p95 = 580ms, 2.3% rate limit errors ⚠️

### Scenario 3: Sustained High Load
- Users: 100 concurrent
- Duration: 1 hour
- Result: p95 = 280ms, stable memory usage ✅
