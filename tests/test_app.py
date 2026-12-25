"""اختبارات خادم البرنامج: يرد دائمًا، ويحفظ اللغة، ويبقى ما دامت النافذة مفتوحة."""

import importlib.machinery
import importlib.util
import json
import os
import threading
import urllib.error
import urllib.request
from unittest import mock

import test_espanso_file as files

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = importlib.machinery.SourceFileLoader("app", os.path.join(ROOT, "app.pyw"))
app = importlib.util.module_from_spec(importlib.util.spec_from_loader("app", loader))
loader.exec_module(app)


class Server(files.FileCase):
    def setUp(self):
        super().setUp()
        settings = os.path.join(os.path.dirname(self.path), "ui", "settings.json")
        patch = mock.patch.object(app, "SETTINGS_FILE", settings, create=True)
        patch.start()
        self.addCleanup(patch.stop)
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def call(self, path, body=None, lang="en"):
        request = urllib.request.Request(
            self.url + path, None if body is None else json.dumps(body).encode("utf-8"),
            {"X-Token": app.TOKEN, "X-Lang": lang})
        with urllib.request.urlopen(request) as response:
            return response.read().decode("utf-8")

    def api(self, *args, **kwargs):
        return json.loads(self.call(*args, **kwargs))

    def test_default_file_is_listed(self):
        self.put(files.DEFAULT)
        got = self.api("/api/matches")
        self.assertTrue(got["ok"])
        self.assertEqual(len(got["matches"]), 3)

    def test_every_failure_gets_an_answer(self):
        self.put("matches: {\n")
        got = self.api("/api/matches")
        self.assertEqual((got["ok"], got["readonly"], got["file"]), (False, True, self.path))
        with mock.patch.object(app.espanso_file, "_read", side_effect=PermissionError("denied")):
            self.assertIn("denied", self.api("/api/matches")["error"])
            self.assertIn("خطأ", self.api("/api/save", {"op": "add", "version": ""}, lang="ar")["error"])
        self.assertFalse(self.api("/api/save", {"nonsense": 1})["ok"])

    def test_save_and_conflict(self):
        self.put(files.SIMPLE)
        version = self.api("/api/matches")["version"]
        body = {"op": "add", "version": version, "trigger": ";c", "replace": "three", "word": True}
        self.assertEqual(self.api("/api/save", body)["matches"][-1]["trigger"], ";c")
        self.assertTrue(self.api("/api/save", {**body, "trigger": ";d"})["conflict"])

    def test_language_is_remembered(self):
        self.assertIn('SAVED_LANG = ""', self.call("/"))
        self.api("/api/lang", {"lang": "en"})
        self.assertIn('SAVED_LANG = "en"', self.call("/"))
        self.api("/api/lang", {"lang": '"; alert(1)'})
        self.assertIn('SAVED_LANG = "en"', self.call("/"))

    def test_token_is_required(self):
        for path, headers in (("/api/save", {"X-Token": "wrong"}), ("/api/lang", {}),
                              ("/api/save", {"X-Token": app.TOKEN, "Host": "evil.example"})):
            request = urllib.request.Request(self.url + path, b"{}", headers)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request)
            self.assertEqual(caught.exception.code, 403)
            caught.exception.close()

    def test_minimized_window_keeps_the_program(self):
        with mock.patch.object(app, "last_ping", 0):
            with mock.patch.object(app, "find_window", return_value=1):
                self.assertTrue(app.in_use())
            with mock.patch.object(app, "find_window", return_value=None):
                self.assertFalse(app.in_use())
