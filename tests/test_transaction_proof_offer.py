"""P5 and exact on EVM by transaction-proof: the buyer sends the transfer (scheme_exact_evm.md, 4). XC-592."""

from __future__ import annotations

import base64
import json
import unittest
from typing import Any

from x402conf import harness as H
from x402conf import verdict

# the offer of the specification's own example (snapshot 06279b23, scheme_exact_evm.md, 4)
OFFER: dict[str, Any] = {
    "scheme": "exact", "network": "eip155:8453", "amount": "10000", "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
    "payTo": "0x209693Bc6afc0C5328bA36FaF03C514EF312287C", "maxTimeoutSeconds": 300,
    "extra": {"assetTransferMethod": "transaction-proof", "paymentFlow": "upfront", "requestBindingProfile": "http:1",
              "requestBindingParams": {"headers": []}}}


class Offer(unittest.TestCase):
    def p5(self, **extra: Any) -> dict[str, Any]:
        a = {**OFFER, "extra": {**OFFER["extra"], **extra}}
        said = json.dumps({"x402Version": 2, "resource": {"url": "https://api.example.com/x"}, "accepts": [a]})
        header = base64.b64encode(said.encode()).decode()
        rows = H.check_402({"status": 402, "headers": {"payment-required": header}, "body": "{}"})
        return next(r for r in rows if r["check"].startswith("P5 "))

    def test_a_sound_offer_by_transaction_proof_passes_p5(self) -> None:
        r = self.p5()
        self.assertTrue(r["pass"], r)

    def test_a_method_that_nobody_knows_still_fails_p5(self) -> None:
        r = self.p5(assetTransferMethod="transaction_proof")
        self.assertFalse(r["pass"])
        self.assertIn("transaction-proof", str(r["detail"]))

    def test_the_look_at_the_unpaid_route_alone_is_no_pass(self) -> None:
        """The twin of ts/src/verdict.ts (K102)."""
        r0, r1 = {"check": "R0 x", "status": "pass"}, {"check": "R1 x", "status": "unsupported"}
        none = "not_graded"
        for status, word in (("unsupported", none), ("not_applicable", none), ("pass", "pass"), ("fail", "fail")):
            said = verdict.members("resource-server", [r0, {**r1, "status": status}], None)["verdict"]
            self.assertEqual(said, word, status)


if __name__ == "__main__":
    unittest.main()
