import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

// Custom metrics
const errorRate = new Rate('errors');
const analysisLatency = new Trend('analysis_latency');

// Test configuration
export const options = {
  stages: [
    { duration: '1m', target: 10 },   // Ramp up to 10 users
    { duration: '3m', target: 50 },   // Ramp up to 50 users
    { duration: '5m', target: 100 },  // Sustained load
    { duration: '2m', target: 200 },  // Spike test
    { duration: '3m', target: 100 },  // Scale back
    { duration: '1m', target: 0 },    // Ramp down
  ],
  thresholds: {
    'http_req_duration': ['p(95)<500'],  // 95% of requests < 500ms
    'http_req_failed': ['rate<0.01'],    // Error rate < 1%
    'errors': ['rate<0.01'],
    'analysis_latency': ['p(99)<1000'],  // 99% of analyses < 1s
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

export default function () {
  // Test 1: Get matches
  const matchesRes = http.get(`${BASE_URL}/api/matches`);
  check(matchesRes, {
    'matches status is 200': (r) => r.status === 200,
    'matches has data': (r) => JSON.parse(r.body).matches.length > 0,
  });
  errorRate.add(matchesRes.status !== 200);

  sleep(1);

  // Test 2: Analyze random match
  const matchId = Math.floor(Math.random() * 8) + 1;
  const start = Date.now();
  const analysisRes = http.post(`${BASE_URL}/api/analyze/${matchId}`);
  const duration = Date.now() - start;

  analysisLatency.add(duration);

  const analysisCheck = check(analysisRes, {
    'analysis status is 200 or 429': (r) => r.status === 200 || r.status === 429,
    'analysis has prediction': (r) => {
      if (r.status === 200) {
        const body = JSON.parse(r.body);
        return body.prediction && body.recommendation;
      }
      return true; // Rate limited is acceptable
    },
  });
  errorRate.add(!analysisCheck && analysisRes.status !== 429);

  sleep(2);
}

// Spike test scenario
export function spike() {
  const res = http.post(`${BASE_URL}/api/analyze/1`);
  check(res, {
    'spike status is 200 or 429': (r) => r.status === 200 || r.status === 429,
  });
}
