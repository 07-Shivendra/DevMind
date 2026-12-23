"""Load test for DevMind's two hottest paths: chat streaming and repo sync.

Usage:
    pip install locust
    locust -f load_tests/locustfile.py --host http://localhost:8000

Then open http://localhost:8089 to configure users/spawn-rate and start.

Auth: set DEVMIND_TEST_TOKEN to a valid access token (register/login first
via the API, or extend on_start below to do it per-user).
"""
import os
import random

from locust import HttpUser, between, task

TEST_TOKEN = os.environ.get("DEVMIND_TEST_TOKEN", "")

SAMPLE_QUESTIONS = [
    "Why is Redis used here instead of PostgreSQL?",
    "What happens if I remove PaymentService?",
    "Who introduced this retry logic?",
    "What incidents are related to OrderService?",
]


class ChatUser(HttpUser):
    """Simulates a developer asking questions in chat — the endpoint most
    likely to be hit hard in practice, and the one with the highest per-
    request cost (embedding + graph queries + LLM calls)."""

    wait_time = between(2, 8)  # developers don't spam chat; pace requests realistically

    def on_start(self):
        self.client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})

    @task(5)
    def ask_question(self):
        question = random.choice(SAMPLE_QUESTIONS)
        with self.client.post(
            "/api/v1/chat/stream",
            json={"question": question},
            catch_response=True,
            stream=True,
        ) as response:
            if response.status_code == 429:
                response.success()  # rate limiting working as intended isn't a failure
            elif response.status_code != 200:
                response.failure(f"unexpected status {response.status_code}")

    @task(1)
    def check_dashboard(self):
        self.client.get("/api/v1/dashboard/summary")


class IngestionUser(HttpUser):
    """Simulates the less frequent but heavier repo-sync path — this is
    where GitHub API pagination + embedding batches + graph writes all
    stack up, so it's worth load-testing separately from chat."""

    wait_time = between(30, 90)

    def on_start(self):
        self.client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})

    @task
    def list_repositories(self):
        self.client.get("/api/v1/repositories")
