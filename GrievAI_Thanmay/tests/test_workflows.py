import os
import tempfile
import unittest

DB_FILE = tempfile.mktemp(prefix="grievai-test-", suffix=".db")
os.environ["GRIEVAI_DB"] = DB_FILE

from fastapi.testclient import TestClient
from backend.app import app, analyze


class NLPTests(unittest.TestCase):
    def test_safety_rule_for_live_wire_is_critical_and_explained(self):
        result = analyze("Live electrical wire hanging near a school; children walk here", "Ward 4")
        self.assertEqual(result["priority"], "Critical")
        self.assertTrue(result["safety_override"])
        self.assertTrue(any("Safety override" in reason for reason in result["explanation"]))

    def test_sentiment_does_not_control_priority(self):
        calm = analyze("Water pipe leak near homes", "Ward 4")
        emotional = analyze("Urgent terrible water pipe leak near homes", "Ward 4")
        self.assertEqual(calm["factors"], emotional["factors"])


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        response = cls.client.post("/api/login", json={"username": "officer", "password": "demo123"})
        cls.headers = {"X-Staff-Token": response.json()["token"]}

    def submit(self, key, text="A broken water pipe is leaking near several homes for three days", locality="Test Ward"):
        return self.client.post("/api/complaints", json={"client_key": key, "text": text, "locality": locality, "language": "English"})

    def test_citizen_app_and_api_docs_are_served(self):
        self.assertIn("GrievAI", self.client.get("/").text)
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_submission_persists_and_is_idempotent(self):
        first = self.submit("test-idempotent-001")
        again = self.submit("test-idempotent-001")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["id"], again.json()["id"])
        self.assertEqual(len(again.json()["history"]), 2)

    def test_feedback_flags_review_and_officer_can_reopen(self):
        created = self.submit("test-feedback-001").json()
        resolved = self.client.patch(f"/api/complaints/{created['id']}/status", headers=self.headers, json={"status": "Resolved", "note": "Work completed"})
        self.assertEqual(resolved.json()["status"], "Resolved")
        review = self.client.post("/api/feedback", json={"complaint_id": created["id"], "rating": 1, "text": "The leak still continues"})
        self.assertEqual(review.json()["status"], "Review Required")
        reopened = self.client.patch(f"/api/complaints/{created['id']}/status", headers=self.headers, json={"status": "Reopened", "note": "Officer review"})
        self.assertEqual(reopened.json()["status"], "Reopened")
        self.assertGreaterEqual(len(reopened.json()["history"]), 5)

    def test_candidate_incident_can_be_officer_confirmed(self):
        one = self.submit("test-incident-a", "Low water pressure from the pipe near the park", "Common Locality").json()
        self.submit("test-incident-b", "Water pipe leakage near the park", "Common Locality")
        incidents = self.client.get("/api/incidents").json()
        match = next(i for i in incidents if i["locality"] == "Common Locality")
        self.assertGreaterEqual(match["count"], 2)
        self.assertEqual(match["status"], "Candidate")
        result = self.client.patch(f"/api/incidents/{match['id']}", headers=self.headers, json={"action": "confirm"})
        self.assertEqual(result.json()["status"], "Confirmed")


if __name__ == "__main__":
    unittest.main()
