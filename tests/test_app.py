import os
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

temp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(temp.name) / "test.db").as_posix()
os.environ["ASSISTANT_MODE"] = "demo"
from socbiz import assistant
from socbiz.main import app


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        temp.cleanup()

    def send(self, text, **extra):
        return self.client.post("/api/chat", json=dict(text=text, **extra))

    def test_planner(self):
        for text in ["Add task: Prepare slides", "Remember: short meetings",
                     "Remind me in 10 minutes to stretch"]:
            self.assertEqual(self.send(text).status_code, 200)
        answer = self.send("Plan my day").json()["answer"]
        self.assertIn("short meetings", answer)
        self.assertIn("Prepare slides", answer)
        items = self.client.get("/api/state").json()["items"]
        reminder = next(item for item in items if item["kind"] == "reminder")
        self.assertTrue(reminder["due"].endswith("+00:00"))
        seconds = (datetime.fromisoformat(reminder["due"]) - datetime.now(timezone.utc)).total_seconds()
        self.assertTrue(590 < seconds <= 600, seconds)
        self.assertTrue(self.client.post(f"/api/items/{reminder['id']}/complete").json()["done"])

    def test_invalid_pdf(self):
        self.assertEqual(self.client.post("/api/documents", files={"file": ("x.pdf", b"oops")}).status_code, 422)

    def test_pdf_qa(self):
        path = Path(__file__).resolve().parents[1] / "examples/studio-handbook.pdf"
        uploaded = self.client.post("/api/documents", files={"file": (path.name, path.read_bytes())})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        result = self.send("How many pages can I print each month?", document_id=uploaded.json()["id"])
        self.assertEqual(result.json()["sources"][0]["page"], 6)
        self.assertIn("forty", result.json()["answer"])

    def test_failed_tool_batch_rolls_back(self):
        response = {"tool_calls": [
            {"function": {"name":"add_task", "arguments":{"title":"Uncommitted task"}}},
            {"function": {"name":"complete_item", "arguments":{"item_id":99999}}},
        ]}
        with patch.object(assistant, "MODE", "ollama"), patch.object(assistant, "generate", return_value=response):
            self.assertEqual(self.send("Update my planner").status_code, 422)
        items = self.client.get("/api/state").json()["items"]
        self.assertFalse(any(i["title"] == "Uncommitted task" for i in items))

    def test_tool_acknowledgment_requires_a_write(self):
        responses = [{"content": "Saved preference."}, {"content": '{"title":"Morning meetings"}'}]
        with patch.object(assistant, "MODE", "ollama"), patch.object(assistant, "generate", side_effect=responses):
            result = self.send("Please save my preference for morning meetings")
        self.assertEqual(result.status_code, 200)
        items = self.client.get("/api/state").json()["items"]
        self.assertTrue(any(i["title"] == "Morning meetings" and i["kind"] == "preference" for i in items))
