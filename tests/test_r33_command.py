"""XC-594: a shop written in Python, with no package of anybody's, is asked by the command whether it charges for an order that
it refuses (R33). Its owner names the wrong order: one POST route sells, and the body decides whether the handler takes it."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import Any

from tests.ports import free_port

ROOT = Path(__file__).resolve().parent.parent
TS = ROOT / "ts"
CLI = TS / "dist" / "src" / "cli.js"
OFFER = {"scheme": "exact", "network": "eip155:84532", "amount": "10000",
         "asset": "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
         "payTo": "0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf", "maxTimeoutSeconds": 60,
         "extra": {"name": "USDC", "version": "2"}}
SHOP = textwrap.dedent('''
    import base64, json, os, sys, urllib.request
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    OFFER, FAULTY = json.loads(sys.argv[1]), "charges" in sys.argv[2:]
    def b64(x): return base64.b64encode(json.dumps(x).encode()).decode()
    def ask(what, payment):
        sent = json.dumps({"x402Version": 2, "paymentPayload": payment, "paymentRequirements": OFFER}).encode()
        r = urllib.request.Request(os.environ["X402_FACILITATOR_URL"] + what, sent, {"content-type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as a: return json.load(a)
        except Exception: return {}
    class Shop(BaseHTTPRequestHandler):
        def out(self, status, body, **headers):
            sent = json.dumps(body).encode()
            self.send_response(status)
            headers = {"content-type": "application/json", "content-length": str(len(sent)), **headers}
            for k, v in headers.items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(sent)
        def do_POST(self):
            order = self.rfile.read(int(self.headers.get("content-length") or 0))
            at = {"url": "http://%s%s" % (self.headers["host"], self.path)}
            due = {"PAYMENT-REQUIRED": b64({"x402Version": 2, "error": "pay first", "resource": at, "accepts": [OFFER]})}
            try: payment = json.loads(base64.b64decode(self.headers["payment-signature"]))
            except Exception: return self.out(402, {"error": "pay first"}, **due)
            if not ask("/verify", payment).get("isValid"): return self.out(402, {"error": "not valid"}, **due)
            known = json.loads(order).get("item") == "mug"
            if not known and not FAULTY: return self.out(400, {"error": "no such item"})
            done = ask("/settle", payment)
            if not known: return self.out(400, {"error": "no such item"})       # the fault: charged, refused, and not told
            if not done.get("success"): return self.out(402, {"error": "not settled"}, **due)
            self.out(200, {"sold": "mug"}, **{"PAYMENT-RESPONSE": b64(done)})
        def log_message(self, *a): pass
    ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), Shop).serve_forever()
''')


def built() -> None:
    """The TypeScript package, built here when it is not: no other test has to have run before this one."""
    if not CLI.is_file():
        for command in (["npm", "ci", "--no-audit", "--no-fund"], ["npm", "run", "build"]):
            subprocess.run(command, cwd=TS, check=True, capture_output=True, timeout=600)


def probe(fault: str = "", refused: bool = True) -> tuple[int, dict[str, Any], str]:
    built()
    with tempfile.TemporaryDirectory() as d:
        at, port = Path(d), free_port()
        (at / "shop.py").write_text(SHOP, encoding="utf-8")
        (at / "mug.json").write_text('{"item": "mug"}', encoding="utf-8")
        (at / "none.json").write_text('{"item": "none such"}', encoding="utf-8")
        start = f"'{sys.executable}' '{at / 'shop.py'}' '{json.dumps(OFFER)}' {fault}".strip()
        named = ["--refused-body", str(at / "none.json")] if refused else ["--error-route", f"http://127.0.0.1:{port}/paid"]
        p = subprocess.run(["node", str(CLI), "probe", "--resource", f"http://127.0.0.1:{port}/paid", "--method", "POST",
                            "--body", str(at / "mug.json"), *named, "--port", "0", "--start", start,
                            "--out", str(at / "report.json")], env={**os.environ, "PORT": str(port)}, capture_output=True,
                           text=True, timeout=240)
        return p.returncode, json.loads((at / "report.json").read_text(encoding="utf-8")), p.stderr


def row(doc: dict[str, Any], cid: str) -> dict[str, Any] | None:
    return next((r for r in doc["results"] if r["check"].startswith(f"{cid} ")), None)


class Command(unittest.TestCase):
    def test_a_sound_shop_passes(self) -> None:
        code, doc, err = probe()
        sold, refused = row(doc, "R1"), row(doc, "R33")
        assert sold is not None and refused is not None, err
        self.assertEqual((sold["status"], refused["status"]), ("pass", "pass"), refused)
        self.assertEqual([refused["detail"][k] for k in ("status", "settlements", "method")], [400, 0, "POST"])
        self.assertEqual(code, 0, err)

    def test_a_shop_that_charges_for_it_is_warned(self) -> None:
        code, doc, err = probe("charges")
        sold, refused = row(doc, "R1"), row(doc, "R33")
        assert sold is not None and refused is not None, err
        self.assertEqual(sold["status"], "pass", "it sells as the sound one does")
        self.assertEqual([refused[k] for k in ("status", "severity")], ["fail", "warning"], refused)
        self.assertIn("refused with 400, the payment was settled, and the answer does not name the transaction",
                      refused["detail"]["error"])
        self.assertRegex(refused["fix"], "#r33$")
        self.assertEqual((doc["summary"]["failed_ids"], code), (["R33"], 0), "R33 alone is red, and a warning fails no run")

    def test_without_such_a_request_it_is_not_run_and_says_what_to_name(self) -> None:
        _, doc, err = probe(refused=False)
        self.assertIsNone(row(doc, "R33"), err)
        needs = next(s["needs"] for s in doc["skipped"] if s["id"] == "R33")
        self.assertIn("--refused-route URL, --refused-body FILE, or both", needs)
        self.assertIn("your handler refuses with a 4xx other than 402", needs)


if __name__ == "__main__":
    unittest.main()
