// XC-594: `x402conf-svm probe` runs R33 with the request that the shop's owner names as refused: an address (--refused-route), a body
// (--refused-body), or both. The shops are ts/example/delivery-server.ts, behind the double that the command starts.
import "./test-pay-to.js";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { BASE_SEPOLIA, startDeliveryServer } from "../example/delivery-server.js";
import { startDouble } from "../src/double.js";
import { probeRoutes, routeProblem } from "../src/route-checks.js";
import { withPorts } from "./ports.js";

const CLI = new URL("../src/cli.js", import.meta.url).pathname, SHOP = new URL("./start-example.js", import.meta.url).pathname;
interface Ran { code: number; err: string; doc: any; r33: any }

async function run(fault: string, args: (base: string) => string[]): Promise<Ran> {
  const dir = mkdtempSync(join(tmpdir(), "r33-")), out = join(dir, "report.json");
  try {
    const { code, err } = await withPorts(1, ([port]) => new Promise<{ code: number; out: string; err: string }>((ok) => execFile(process.execPath,
      [CLI, "probe", "--resource", `http://127.0.0.1:${port}/ok`, "--port", "0", "--start", `node ${SHOP} delivery ${fault}`.trim(), "--out", out, ...args(`http://127.0.0.1:${port}`)],
      { env: { ...process.env, PORT: String(port) }, timeout: 120_000 }, (e, o, err) => ok({ code: Number(e?.code ?? 0), out: o, err }))));
    const doc = JSON.parse(readFileSync(out, "utf8"));
    return { code, err, doc, r33: doc.results.find((r: any) => r.check.startsWith("R33 ")) };
  } finally { rmSync(dir, { recursive: true, force: true }); }
}

test("the command runs R33 with the request the owner names, and a sound shop passes", async () => {
  const { code, doc, r33, err } = await run("", (base) => ["--refused-route", `${base}/refuses`]);
  assert.equal(r33?.status, "pass", err);
  assert.deepEqual([r33.detail.status, r33.detail.settlements, r33.severity, code], [400, 0, "warning", 0], err);
  assert.equal(doc.buyer_facts.failed_call.by_check.R33, "passed");
  assert.ok(!(doc.skipped ?? []).some((s: any) => s.id === "R33"), "it ran, so it isn't named as left out");
});

test("the command runs R33 with the request the owner names, and a shop that charges for it is warned", async () => {
  const { code, doc, r33, err } = await run("settle_unnamed", (base) => ["--refused-route", `${base}/refuses`]);
  assert.deepEqual([r33?.status, r33?.severity, r33?.detail.settlements], ["fail", "warning", 1], err);
  assert.match(r33.detail.error, /refused with 400, the payment was settled, and the answer does not name the transaction/);
  // this shop names no settlement to anybody, so R10 is red too and the run ends with 1; the shop of tests/test_r33_command.py sells well, and its run ends with 0
  assert.deepEqual([doc.summary.failed_ids, code], [["R10", "R33"], 1], err);
});

test("without such a request R33 is not run and says what to name", async () => {
  const { doc, r33, err } = await run("", (base) => ["--error-route", `${base}/fail`]);
  assert.equal(r33, undefined, err);
  const left = doc.skipped.find((s: any) => s.id === "R33");
  assert.match(left.needs, /^--refused-route URL, --refused-body FILE, or both: a paid request of yours that your handler refuses with a 4xx other than 402/);
  const listed = await new Promise<string>((ok) => execFile(process.execPath, [CLI, "probe", "--list-checks"], (_e, o) => ok(o)));
  assert.equal(JSON.parse(listed).checks.find((c: any) => c.id === "R33").needs, left.needs);
});

test("a refused body goes to the route on POST, or on the method given, and an address alone takes the route's own request", async () => {
  const dir = mkdtempSync(join(tmpdir(), "r33-")), file = join(dir, "order.json"), wrong = '{"item": "none such"}', order = '{"item": "mug"}';
  writeFileSync(file, wrong);
  const net = { network: BASE_SEPOLIA };
  try {
    for (const [shopTakes, route, options, want] of [
      ["POST", {}, { "refused-body": file }, ["POST", wrong]],
      ["PUT", { method: "PUT", body: order }, { "refused-body": file }, ["PUT", wrong]],
      ["POST", { method: "POST", body: order }, {}, ["POST", order]],
    ] as const) {
      const double = await startDouble(0), s = await startDeliveryServer(double.url, "", BASE_SEPOLIA, 0, shopTakes);
      try {
        const at: Record<string, string> = Object.keys(options).length ? { resource: `${s.base}/cannot` } : { resource: `${s.base}/ok`, "refused-route": `${s.base}/cannot` };
        const { results } = await probeRoutes({ ...at, ...options }, double, net, 15_000, route);
        assert.deepEqual(results.map((r) => [r.check.split(" ")[0], r.status]), [["R33", "pass"]], JSON.stringify(results));
        assert.deepEqual(s.asked.map((a) => [a.method, a.body, a.paid]), [[...want, false], [...want, true]]);
      } finally { await s.close(); await double.close(); }
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("what cannot be sent is refused before anything is started", () => {
  const dir = mkdtempSync(join(tmpdir(), "r33-")), json = join(dir, "a.json"), text = join(dir, "a.txt"), at = "http://127.0.0.1:1/paid", far = "https://shop.example/paid";
  writeFileSync(json, "{}"); writeFileSync(text, "item=none");
  try {
    for (const [options, words] of [
      [{ "refused-route": at }, /needs --resource/], [{ resource: at, "refused-route": "ftp://127.0.0.1/x" }, /--refused-route takes an http or https URL/],
      [{ resource: at, "refused-route": far }, /--refused-route off loopback needs --operator-permission/],
      [{ resource: far, "refused-body": json }, /--refused-body off loopback needs --operator-permission/],
      [{ resource: at, "refused-body": join(dir, "none.json") }, /--refused-body: .* cannot be read \(ENOENT\)/],
      [{ resource: at, "refused-body": text }, /--refused-body .* holds no JSON/],
    ] as [Record<string, string>, RegExp][]) assert.match(routeProblem(options) ?? "", words);
    for (const options of [{ resource: at, "refused-route": at, "refused-body": json }, { resource: far, "refused-body": json, "operator-permission": "our own shop" }]) {
      assert.equal(routeProblem(options as any), null);
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
