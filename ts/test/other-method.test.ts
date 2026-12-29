// XC-592 (K100): an exact offer on EVM may ask for a transfer the suite can't write, such as transaction-proof, where the buyer sends it. A sound shop
// refuses any other payment for it: that is no fault of the shop, so such an offer is not paid, and one the suite can pay is taken before it.
import "./test-pay-to.js";
import assert from "node:assert/strict";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { test } from "node:test";
import { startDouble } from "../src/double.js";
import { probe } from "../src/probe.js";
import { reportWords } from "../src/verdict.js";
import { exactOffer, payableFirst, whyUnsignable } from "../src/signer.js";

const BASE = "eip155:84532", b64 = (o: unknown): string => Buffer.from(JSON.stringify(o)).toString("base64");
const offer = (method?: string | null, amount = "1000"): any => ({ scheme: "exact", network: BASE, amount, asset: "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
  payTo: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC", maxTimeoutSeconds: 60,
  extra: { name: "USDC", version: "2", ...(method === undefined ? {} : { assetTransferMethod: method }), ...(method === "transaction-proof" ? { paymentFlow: "upfront" } : {}) } });

/** A sound shop: it asks the payment service about an eip3009 payment for an eip3009 offer, and refuses each other one itself. With
 * `trusts` it looks at nothing and leaves that to the payment service. */
async function shop(accepts: any[], facilitator: string, f: (url: string, sent: any[]) => Promise<void>, trusts = false): Promise<void> {
  const sent: any[] = [];
  const s = http.createServer(async (q, r) => {
    const no = () => r.writeHead(402, { "payment-required": b64({ x402Version: 2, resource: { url: `http://${q.headers.host}/x` }, accepts }) }).end("{}");
    const raw = q.headers["payment-signature"];
    if (!raw) return no();
    const p = JSON.parse(Buffer.from(String(raw), "base64").toString());
    sent.push(p);
    if (!trusts && ((p.accepted?.extra?.assetTransferMethod ?? "eip3009") !== "eip3009" || !p.payload?.authorization)) return no();
    // an answer that nobody can read is no yes (the probe has the payment service fail on purpose)
    const ask = async (path: string): Promise<any> => fetch(facilitator + path, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ x402Version: 2, paymentPayload: p, paymentRequirements: p.accepted }) }).then((x) => x.json()).catch(() => ({}));
    if ((await ask("/verify")).isValid !== true) return no();
    const done = await ask("/settle");
    if (done.success !== true) return no();
    r.writeHead(200, { "payment-response": b64(done) }).end("goods");
  });
  await new Promise<void>((ok) => s.listen(0, "127.0.0.1", ok));
  try { await f(`http://127.0.0.1:${(s.address() as AddressInfo).port}/x`, sent); } finally { s.closeAllConnections(); s.close(); }
}
const r1 = (out: any[]): any => out.find((r) => r.check.startsWith("R1 "));

for (const method of ["transaction-proof", "erc7710"]) {
  test(`a sound shop that sells by ${method} alone fails nothing for it: no payment is sent, and the reason names the method`, async () => {
    const double = await startDouble(0);
    try {
      await shop([offer(method)], double.url, async (url, sent) => {
        const out = await probe(url, double, { network: BASE });
        assert.equal(sent.length, 0);
        assert.deepEqual(out.filter((r) => r.status === "fail"), []);
        assert.equal(r1(out).status, "unsupported");
        assert.match(String((r1(out).detail as any).reason), new RegExp(`${method}.*assetTransferMethod`));
      });
    } finally { await double.close(); }
  });
  test(`where an eip3009 offer stands behind one by ${method}, that one is paid and the shop is graded`, async () => {
    const double = await startDouble(0);
    try {
      await shop([offer(method), offer(undefined, "2000")], double.url, async (url, sent) => {
        const out = await probe(url, double, { network: BASE });
        assert.equal(r1(out).status, "pass", JSON.stringify(r1(out)));
        assert.ok(sent.every((p) => p.accepted === undefined || p.accepted.amount === "2000"), JSON.stringify(sent[0]?.accepted));
      });
    } finally { await double.close(); }
  });
}

// permit2 alone: the suite pays it by eip3009. Who takes that is graded as before; who looks and refuses is right, and nothing is known of the rest.
test("a shop that sells by permit2 alone and refuses the suite's eip3009 payment for it is not graded, fails nothing and passes no paid check", async () => {
  const double = await startDouble(0);
  try {
    await shop([offer("permit2")], double.url, async (url, sent) => {
      const out = await probe(url, double, { network: BASE });
      assert.ok(sent.length > 0, "it is asked");
      assert.deepEqual(out.filter((r) => r.status === "fail").map((r) => r.check), []);
      assert.equal(r1(out).status, "unsupported");
      assert.match(String((r1(out).detail as any).reason), /permit2/);
      assert.deepEqual(out.filter((r) => r.pass).map((r) => r.check.split(" ")[0]), ["R0"]);
    });
  } finally { await double.close(); }
});

test("a shop that sells by permit2 alone, asks its payment service, hears yes and serves nothing still fails R1", async () => {
  const double = await startDouble(0);
  const s = http.createServer(async (q, r) => {
    const raw = q.headers["payment-signature"], accepts = [offer("permit2")];
    if (raw) {
      const p = JSON.parse(Buffer.from(String(raw), "base64").toString());
      for (const path of ["/verify", "/settle"]) await fetch(double.url + path, { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ x402Version: 2, paymentPayload: p, paymentRequirements: p.accepted }) }).then((x) => x.text()).catch(() => "");
    }
    r.writeHead(402, { "payment-required": b64({ x402Version: 2, resource: { url: `http://${q.headers.host}/x` }, accepts }) }).end("{}");
  });
  await new Promise<void>((ok) => s.listen(0, "127.0.0.1", ok));
  try {
    assert.equal(r1(await probe(`http://127.0.0.1:${(s.address() as AddressInfo).port}/x`, double, { network: BASE })).status, "fail");
  } finally { s.closeAllConnections(); s.close(); await double.close(); }
});

test("a shop that sells by permit2 alone and hands the payment to its payment service is graded as before", async () => {
  const double = await startDouble(0);
  try {
    await shop([offer("permit2")], double.url, async (url) => {
      const out = await probe(url, double, { network: BASE });
      assert.equal(r1(out).status, "pass", JSON.stringify(r1(out)));
    }, true);
  } finally { await double.close(); }
});

test("a probe in which the look at the unpaid route alone passed is not graded, and no pass", async () => {
  const double = await startDouble(0);
  try {
    await shop([offer("transaction-proof")], double.url, async (url) => {
      const out = await probe(url, double, { network: BASE });
      assert.deepEqual(out.filter((r) => r.status === "pass").map((r) => r.check.split(" ")[0]), ["R0"]);
      assert.equal(reportWords("resource-server", out).verdict, "not_graded");
    });
  } finally { await double.close(); }
  const row = (check: string, status: string) => ({ check, status });
  assert.equal(reportWords("resource-server", [row("R0 x", "pass"), row("R12 x", "not_applicable")]).verdict, "not_graded");
  assert.equal(reportWords("resource-server", [row("R0 x", "pass"), row("R1 x", "pass")]).verdict, "pass");
  assert.equal(reportWords("resource-server", [row("R0 x", "pass"), row("R1 x", "fail")]).verdict, "fail");
});

test("the order of the offers: what the suite signs, then permit2, then the rest; the shop's order within each, and what is no list stays", () => {
  const all = [offer("transaction-proof", "1"), offer("permit2", "2"), offer(null, "3"), offer("eip3009", "4"), offer(undefined, "5")];
  assert.deepEqual(payableFirst(all).map((a: any) => a.amount), ["3", "4", "5", "2", "1"]);
  assert.deepEqual(all.map((a) => a.amount), ["1", "2", "3", "4", "5"], "the shop's own list is not touched");
  assert.equal(exactOffer(all, BASE).amount, "3");
  assert.equal(payableFirst("x"), "x");
  assert.equal(payableFirst(undefined), undefined);
  assert.equal(whyUnsignable(offer("permit2")), null, "a permit2 offer is paid as before");
});
