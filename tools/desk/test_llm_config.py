"""Model configuration and credential tests using an isolated local service."""
import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tempfile
import threading
import unittest
from unittest.mock import patch

import library
import llm_config as llm


class ModelConfigTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        (self.root / "config").mkdir()
        self.legacy = self.root / "config/daily.json"
        self.path = self.root / "llm.json"
        self.legacy.write_text(json.dumps({
            "ai": {"endpoint": "https://api.deepseek.com/chat/completions",
                   "model": "old-model", "enabled": True, "key_env": "TEST_LLM_KEY"},
            "unrelated": {"keep": True}
        }), encoding="utf-8")
        self.before = self.legacy.read_bytes()
        self.enterContext(patch.dict(os.environ, SHIBEI_LLM_SETTINGS=str(self.path),
                                     TEST_LLM_KEY="fixture-token"))
        self.requests = []
        received = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append((self.path, self.headers.get("Authorization"), payload))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]}')

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = f"http://127.0.0.1:{server.server_port}/v1"

    def call(self, op, **values):
        return llm.dispatch(self.root, {"op": op, **values})

    def choices(self, **values):
        return dict({"endpoint": self.address, "model": "local-model", "enabled": True,
                     "credential": "none", "protocol": "standard", "thinking": False}, **values)

    def test_original_settings_and_reset(self):
        original = self.call("status")
        self.assertEqual(original["model"], "old-model")
        self.assertTrue(original["has_key"])
        self.assertNotIn("key_env", original)
        self.assertFalse(self.path.exists())
        self.call("save", **self.choices())
        self.assertEqual(self.call("status")["model"], "local-model")
        self.assertEqual(self.call("reset"), original)
        self.assertEqual(self.legacy.read_bytes(), self.before)

    def test_connect_unsaved_local_without_key(self):
        self.assertEqual(self.call("test", **self.choices()), {"ok": True})
        path, auth, payload = self.requests[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertIsNone(auth)
        self.assertEqual(payload["model"], "local-model")
        self.assertNotIn("thinking", payload)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.legacy.read_bytes(), self.before)

    @unittest.skipUnless(os.name == "nt", "DPAPI needs Windows")
    def test_encrypted_credentials_and_provider(self):
        secret = "local-fixture-12345"
        result = self.call("save", **self.choices(credential="new", key=secret, protocol="vllm"))
        self.assertTrue(result["has_key"])
        self.assertNotIn(secret, json.dumps(result))
        self.assertNotIn(secret, self.path.read_text(encoding="utf-8"))
        self.call("test", **self.choices(credential="keep", protocol="vllm"))
        _, auth, payload = self.requests[-1]
        self.assertEqual(auth, "Bearer " + secret)
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
        self.call("test", **self.choices(credential="keep", protocol="vllm", thinking=True))
        self.assertEqual(self.requests[-1][2]["chat_template_kwargs"], {"enable_thinking": True})
        self.assertEqual(self.legacy.read_bytes(), self.before)

    def test_cannot_send_previous_key_to_changed_endpoint(self):
        with self.assertRaises(ValueError):
            self.call("test", **self.choices(credential="keep"))
        self.assertFalse(self.requests)

    def test_equivalent_configuration_keeps_paid_cache(self):
        old, _ = llm.current(self.root)
        self.call("save", **self.choices(endpoint=old["endpoint"], model=old["model"],
                                       protocol="auto", credential="keep"))
        current, key = llm.current(self.root)
        self.assertIsNone(llm.cache_scope(self.root, current))
        self.assertEqual(key, "fixture-token")
        self.assertEqual(llm.thinking(current), {"thinking": {"type": "disabled"}})
        self.call("save", **self.choices())
        current, _ = llm.current(self.root)
        self.assertEqual(llm.cache_scope(self.root, current)[0], self.address + "/chat/completions")

    def test_recover_settings_file(self):
        self.path.write_text("{broken", encoding="utf-8")
        self.assertTrue(self.call("status")["problem"])
        self.call("save", **self.choices())
        self.assertFalse(self.call("status")["problem"])


if __name__ == "__main__":
    unittest.main()
