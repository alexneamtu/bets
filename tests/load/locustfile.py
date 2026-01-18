from locust import HttpUser, task, between
import random

class BettingOptimizerUser(HttpUser):
    wait_time = between(1, 3)  # Wait 1-3 seconds between requests

    def on_start(self):
        """Setup: Get available matches"""
        response = self.client.get("/api/matches")
        if response.status_code == 200:
            self.matches = response.json()["matches"]
        else:
            self.matches = []

    @task(3)
    def get_matches(self):
        """Fetch matches list (most common operation)"""
        with self.client.get("/api/matches", catch_response=True) as response:
            if response.status_code == 200:
                data = response.json()
                if len(data["matches"]) > 0:
                    response.success()
                else:
                    response.failure("No matches returned")
            else:
                response.failure(f"Got status code {response.status_code}")

    @task(1)
    def analyze_match(self):
        """Analyze random match"""
        if not self.matches:
            return

        match = random.choice(self.matches)
        match_id = match["id"]

        with self.client.post(
            f"/api/analyze/{match_id}",
            catch_response=True,
            name="/api/analyze/[id]"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if "prediction" in data and "recommendation" in data:
                    response.success()
                else:
                    response.failure("Missing prediction or recommendation")
            elif response.status_code == 429:
                response.failure("Rate limit exceeded")
            else:
                response.failure(f"Got status code {response.status_code}")

    @task(2)
    def health_check(self):
        """Health check endpoint"""
        self.client.get("/health", name="/health")

class StressTestUser(HttpUser):
    """Stress test scenario: Heavy prediction load"""
    wait_time = between(0.1, 0.5)

    @task
    def rapid_analysis(self):
        """Rapid-fire analysis requests"""
        for i in range(1, 9):  # Analyze all 8 mock matches
            self.client.post(f"/api/analyze/{i}", name="/api/analyze/[id]")
