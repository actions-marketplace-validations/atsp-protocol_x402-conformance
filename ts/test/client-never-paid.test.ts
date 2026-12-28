// Three checks look at the payment that a client sends. From a client that sends none they learn nothing, and they say so: not graded, and never a failure.
// That such a client doesn't pay is C1's to say, once.
import "./test-pay-to.js";
import assert from "node:assert/strict";
import { test } from "node:test";
import { checkClientHandles402 } from "../src/client-status.js";
import { checkClientEchoesExtensions } from "../src/client-echo.js";
import { checkClientHeaderEncoding } from "../src/client-header.js";
import { checkClientRedirect } from "../src/client-redirect.js";
import { startDouble } from "../src/double.js";
import { payingClient } from "../example/client-version-clients.js";
import { BASE_SEPOLIA, startRetryServer } from "../example/retry-server.js";

const CHECKS = { C7: checkClientRedirect, C8: checkClientHeaderEncoding, C10: checkClientEchoesExtensions };
const asked = async (check: (typeof CHECKS)[keyof typeof CHECKS], client: (url: string) => Promise<Response>) => {
  const d = await startDouble(0), s = await startRetryServer(d.url, "", BASE_SEPOLIA);
  try { return await check(client, s.url, d) as { status?: string; pass: boolean; detail: { reason?: string; error?: string } }; }
  finally { await s.close(); await d.close(); }
};

test("C7, C8 and C10 are not graded for a client that never pays, and C1 is what fails it", async () => {
  for (const [id, check] of Object.entries(CHECKS))
    for (const [how, client] of [["hands the 402 back", (u: string) => fetch(u)], ["raises an error", async () => { throw new Error("I pay nobody"); }]] as const) {
      const r = await asked(check, client);
      assert.deepEqual([r.status, r.pass], ["unsupported", false], `${id}, ${how}: ${JSON.stringify(r)}`);
      assert.match(r.detail.reason ?? "", /so nothing was graded/, `${id}, ${how}`);
      assert.equal(r.detail.error, undefined, `${id}, ${how}`);
    }
  const d = await startDouble(0), s = await startRetryServer(d.url, "", BASE_SEPOLIA);
  try { assert.equal((await checkClientHandles402((u) => fetch(u), s.url, d)).pass, false); } finally { await s.close(); await d.close(); }
});

test("C7, C8 and C10 still pass a client that pays", async () => {
  for (const [id, check] of Object.entries(CHECKS)) {
    const r = await asked(check, id === "C7" ? async (u) => payingClient(BASE_SEPOLIA, "")(u).catch(() => new Response(null, { status: 599 })) : payingClient(BASE_SEPOLIA, ""));
    if (id !== "C7") assert.equal(r.pass, true, `${id}: ${JSON.stringify(r)}`);
    else assert.notEqual(r.status, "unsupported", JSON.stringify(r));   // it paid, so C7 has something to judge
  }
});
