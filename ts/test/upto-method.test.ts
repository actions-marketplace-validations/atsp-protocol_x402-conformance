// XC-592: upto on EVM has two asset transfer methods since the specification's snapshot 06279b23, permit2 and eip3009. The suite pays by
// permit2: a sound shop that offers eip3009 alone is sent nothing and is told why, and beside a permit2 offer that one is paid.
import "./test-pay-to.js";
import assert from "node:assert/strict";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { test } from "node:test";
import { probeUpto, startSchemeDouble } from "../src/schemes.js";
import { BASE_SEPOLIA } from "../example/upto-server.js";

const b64 = (o: unknown): string => Buffer.from(JSON.stringify(o)).toString("base64");
const offer = (method: string | undefined, amount: string) => ({ scheme: "upto", network: BASE_SEPOLIA, amount,
  asset: "0x036CbD53842c5426634e7929541eC2318f3dCF7e", payTo: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC", maxTimeoutSeconds: 60,
  extra: { name: "USDC", version: "2", facilitatorAddress: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8", ...(method ? { assetTransferMethod: method } : {}) } });

/** A shop that refuses every payment and keeps what it was sent. */
async function shop(accepts: unknown[], f: (url: string, sent: any[]) => Promise<void>): Promise<void> {
  const sent: any[] = [];
  const s = http.createServer((q, r) => {
    const paid = q.headers["payment-signature"];
    if (paid) sent.push(JSON.parse(Buffer.from(String(paid), "base64").toString()));
    r.writeHead(402, { "payment-required": b64({ x402Version: 2, resource: { url: `http://${q.headers.host}/m` }, accepts }) }).end("{}");
  });
  await new Promise<void>((ok) => s.listen(0, "127.0.0.1", ok));
  try { await f(`http://127.0.0.1:${(s.address() as AddressInfo).port}/m`, sent); } finally { s.closeAllConnections(); s.close(); }
}

test("a shop that offers upto by eip3009 alone is sent no permit2 payment, and the reason names the method", async () => {
  const double = await startSchemeDouble(0);
  try {
    await shop([offer("eip3009", "10000")], async (url, sent) => {
      const [u1, u2, u3, u4] = await probeUpto(url, double, { network: BASE_SEPOLIA });
      assert.equal(sent.length, 0, "nothing is sent");
      for (const u of [u1, u2, u4]) {
        assert.equal(u.status, "unsupported", JSON.stringify(u));
        assert.match(String((u.detail as any).reason), /assetTransferMethod "eip3009".*permit2 alone/);
      }
      assert.equal(u3.status, "pass", "the offer itself is still read");
    });
  } finally { await double.close(); }
});

test("where a permit2 offer stands behind an eip3009 one, the permit2 offer is the one that is paid", async () => {
  const double = await startSchemeDouble(0);
  try {
    for (const second of ["permit2", undefined]) {
      await shop([offer("eip3009", "10000"), offer(second, "20000")], async (url, sent) => {
        await probeUpto(url, double, { network: BASE_SEPOLIA });
        assert.ok(sent.length > 0, "a payment is sent");
        for (const p of sent) assert.deepEqual([p.accepted.amount, p.accepted.extra.assetTransferMethod], ["20000", second]);
      });
    }
  } finally { await double.close(); }
});
