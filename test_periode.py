"""Tests Streamlit sur des exports entièrement fictifs."""
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


def conversation(key, timestamp, title="Python"):
    nodes = {}
    for role in ("user", "assistant"):
        nodes[role] = {"message": {
            "id": role, "author": {"role": role}, "create_time": timestamp,
            "content": {"parts": ["bonjour exemple"]},
        }}
    return {"id": key, "title": title, "mapping": nodes}


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.rows = [conversation("a", 1704067200), conversation("b", 1704153600, "Cuisine")]
        self.files = self.enterContext(patch.object(Path, "rglob", return_value=[]))
        self.app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=45)
        self.app.run()
        self.assertTrue(self.app.warning)

    def verify(self):
        self.assertFalse(self.app.exception, [e.value for e in self.app.exception])

    def click(self, key):
        self.app.button(key=key).click().run()
        self.verify()

    def upload(self, *files):
        widget = self.app.file_uploader[0].clear()
        for name, content in files:
            widget.upload(name, content)
        widget.run()
        self.click("importer_export")

    def test_pages_and_filters(self):
        self.upload(*[(f"conversations-{i}.json", json.dumps([row]).encode())
                      for i, row in enumerate(self.rows)])
        app = self.app
        self.assertEqual(len(app.session_state["import_actif"][1]), 4)
        for i in range(4):
            self.click(f"nav_{i}")
            self.assertEqual(len(app.get("plotly_chart")), 2)
        day = date(2024, 1, 2)
        app.date_input[0].set_value((day, day)).run()
        app.multiselect(key="themes").set_value(["Vie quotidienne"]).run()
        self.verify()
        self.assertEqual(len(app.get("plotly_chart")), 2)
        app.selectbox(key="auteurs").select("Assistant").run()
        self.verify()
        self.assertFalse(app.get("plotly_chart"))
        self.click("reset")
        self.assertEqual(app.date_input[0].value, (date(2024, 1, 1), day))
        self.click("prepare_rapport_pdf")
        self.assertEqual(len(app.get("download_button")), 2)

    def test_invalid_and_replacement(self):
        for name, content in [("bad.zip", b"bad"), ("conversations.json", b"[]"),
                              ("conversations.json", b"[{}]"), ("conversations.json", b"[{")]:
            self.upload((name, content))
            self.assertTrue(self.app.error)
        for row in self.rows:
            self.upload(("conversations.json", json.dumps([row]).encode()))
            frame = self.app.session_state["import_actif"][0]
            self.assertEqual(frame.conversation_id.tolist(), [row["id"]])

    def test_refresh(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            first = Path(folder) / "conversations-000.json"
            first.write_text(json.dumps(self.rows[:1]), encoding="utf-8")
            self.files.return_value = [first]
            self.app.run()
            self.verify()
            self.assertEqual(len(self.app.multiselect[0].options), 1)
            second = Path(folder) / "conversations-001.json"
            second.write_text(json.dumps(self.rows[1:]), encoding="utf-8")
            self.files.return_value = [first, second]
            self.click("actualiser")
            self.assertEqual(len(self.app.multiselect[0].options), 2)
