import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode

from tests.test_parser import report
from triage.server import server


class WebTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.http = server(Path(folder.name) / "db.sqlite3", 0)
        self.addCleanup(self.http.server_close)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(self.http.shutdown)

    def request(self, url, data=None, status=200, header=True):
        client = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            client.request(
                "POST" if data is not None else "GET",
                url,
                data,
                {"X-Triage": "1"} if header else {},
            )
            response = client.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())
        finally:
            client.close()

    def test_read_import_paginate_and_reset(self):
        self.assertEqual(self.request("/api/state")["week"], 0)
        data = "".join(report(str(i)) for i in range(21)).encode()
        self.assertEqual(self.request("/api/import?name=a.txt", data)["added"], 21)
        self.assertEqual(self.request("/api/import?name=b.txt", data)["duplicates"], 21)
        issue = self.request("/api/state")["issues"][0]
        self.assertEqual(issue["status"], "quiet")
        self.assertEqual(self.request("/api/state?week=1")["issues"][0]["status"], "new")
        page = self.request("/api/issue?week=2&id=1&page=1")
        self.assertEqual(len(page["reports"]), 1)
        rid = page["reports"][0]["id"]
        self.assertIn("bake", self.request("/api/trace?" + urlencode({"id": rid}))["trace"])
        self.request("/api/reset", b"", 403, header=False)
        self.assertTrue(self.request("/api/reset", b"")["ok"])
        self.assertEqual(self.request("/api/state")["issues"], [])

    def test_bad_file_and_unknown_parameters(self):
        result = self.request("/api/import?name=bad.txt", b"garbage\xff\n" + report().encode())
        self.assertEqual((result["added"], result["invalid"]), (1, 1))
        self.request("/api/issue?id=1&week=1000", status=400)
        self.request("/api/trace?id=x", status=400)
        self.request("/../triage.sqlite3", status=404)
