"""What the double of facilitator_svm_double.py says, with TERMS=1, to split payments and to a paid token account: sound
ones, and for each the same with one thing wrong. One JSON line; ts/test/transaction-versions.test.ts reads it (XC-592)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from typing import Any

from tests.test_facilitator_command import ROOT, free_port

from x402conf import svm
from x402conf.svm_double import NETWORK, TOKEN

HASH = svm.b58encode(b"\7" * 32)


def main() -> None:
    port = free_port()
    env = {**os.environ, "PYTHONPATH": "src", "TERMS": "1", "FAULT": "", "PORT": str(port)}
    double = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "facilitator_svm_double.py")], cwd=ROOT, env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(base + "/supported", timeout=5) as r:
                    extra = json.loads(r.read())["kinds"][0]["extra"]
                break
            except OSError:
                time.sleep(0.1)
        fee, seed = extra["feePayer"], svm.throwaway_key()
        me = svm.b58encode(svm.public(seed))
        shop, other, stranger = (svm.b58encode(svm.public(svm.throwaway_key())) for _ in range(3))

        def to(who: str, amount: int) -> svm.Instruction:
            return svm.transfer(svm.token_account(me, TOKEN), TOKEN, svm.token_account(who, TOKEN), me, amount)

        def account(who: str) -> svm.Instruction:
            accounts = [fee, svm.token_account(who, TOKEN), who, TOKEN, svm.SYSTEM_PROGRAM, svm.TOKEN_PROGRAM]
            return svm.ATA_PROGRAM, accounts, b"\1"

        def said(terms: dict[str, Any], *moves: svm.Instruction) -> Any:
            offer = {"scheme": "exact", "network": NETWORK, "amount": "10000", "asset": TOKEN, "payTo": shop,
                     "maxTimeoutSeconds": 60, "extra": {"feePayer": fee, **terms}}
            raw = svm.payment(fee, seed, seed, TOKEN, shop, 0, HASH, instead=list(moves))
            body = json.dumps({"x402Version": 2, "paymentRequirements": offer, "paymentPayload": {
                "x402Version": 2, "accepted": offer, "payload": {"transaction": raw}}}).encode()
            q = urllib.request.Request(base + "/verify", body, {"content-type": "application/json"})
            with urllib.request.urlopen(q, timeout=10) as r:
                return json.loads(r.read())

        splits = {"splits": [{"payTo": other, "amount": "500"}]}
        paid_account = {"ataCreationRequired": True}
        print(json.dumps({
            "advertised": {k: extra.get(k) for k in ("maxSplits", "ataCreationSponsored")},
            "split": said(splits, to(shop, 9500), to(other, 500)),
            "split_leg_missing": said(splits, to(shop, 9500)),
            "split_leg_short": said(splits, to(shop, 9501), to(other, 499)),
            "account": said(paid_account, account(shop), to(shop, 10000)),
            "account_of_a_stranger": said(paid_account, account(stranger), to(shop, 10000)),
            "account_not_marked": said({}, account(shop), to(shop, 10000))}))
    finally:
        double.kill()
        double.wait()


if __name__ == "__main__":
    main()
