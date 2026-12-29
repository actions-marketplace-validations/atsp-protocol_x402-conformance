// XC-592: what a facilitator on Solana may advertise since the specification's snapshot 06279b23, and what `x402conf facilitator` says of a sound one:
// the message versions it takes (SVM exact 1.5), split payments, and a recipient's token account that the fee payer pays for (5).
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { freePort } from "./ports.js";

const ROOT = fileURLToPath(new URL("../../../", import.meta.url)), ENV = { ...process.env, PYTHONPATH: "src" };

async function python(args: string[]): Promise<{ code: number | null; out: any }> {
  const child = spawn("python3", args, { cwd: ROOT, env: ENV });
  let text = "", err = "";
  child.stdout.on("data", (d) => { text += d; });
  child.stderr.on("data", (d) => { err += d; });
  const code = await new Promise<number | null>((ok) => child.on("close", ok));
  assert.ok(text, err);
  return { code, out: JSON.parse(text) };
}
async function graded(env: string): Promise<{ code: number | null; out: any; byId: Record<string, any> }> {
  const port = await freePort();
  const { code, out } = await python(["-m", "x402conf", "facilitator", "--url", `http://127.0.0.1:${port}`,
    "--start", `${env} PORT=${port} exec python3 tests/facilitator_svm_double.py`]);
  return { code, out, byId: Object.fromEntries(out.results.map((r: any) => [r.check.split(" ")[0], r])) };
}
const judged = (byId: Record<string, any>): string[] => Object.keys(byId).filter((i) => i.startsWith("F") && ["pass", "fail"].includes(byId[i].status));

test("a facilitator that advertises version 1 alone and refuses a version 0 payment is not run, and says why", async () => {
  const { code, out, byId } = await graded("VERSIONS='[1]' FAULT=not_version_0");
  assert.match(out.control.reason, /takes transaction version 1 alone \(extra\.transactionVersions/);
  assert.equal(out.control.answer, undefined, "nothing was sent, so no answer is held against it");
  assert.deepEqual([code, out.verdict, judged(byId)], [2, "not_graded", []]);
  assert.deepEqual([byId.F1.status, byId.F1.detail.reason], ["not_run", out.control.reason]);
});

test("a facilitator that advertises no version, or version 0, and refuses a version 0 payment still fails", async () => {
  // as before: the sound payment is refused, so the command ends with 2 and nothing passes; the versions are no excuse
  for (const versions of ["", "[0]", "[0,1]"]) {
    const { code, out, byId } = await graded(`VERSIONS='${versions}' FAULT=not_version_0`);
    assert.deepEqual([code, out.verdict, out.complete, judged(byId)], [2, "not_graded", false, []], versions);
    assert.equal(out.control.reason, "the sound payment was not accepted, so a refusal proves nothing");
    assert.equal(out.control.answer.said, "refused");
  }
});

let terms: Promise<{ out: any }> | undefined;
const said = async (): Promise<any> => (await (terms ??= python(["-m", "tests.svm_terms"]))).out;

test("a sound split payment as advertised passes F21", async () => {
  const x = await said();
  assert.equal(x.advertised.maxSplits, 8);
  assert.equal(x.split.isValid, true, JSON.stringify(x.split));
  for (const k of ["split_leg_missing", "split_leg_short"]) assert.equal(x[k].isValid, false, k);
  const { code, out, byId } = await graded("TERMS=1");
  assert.deepEqual([byId.F21.status, code, out.verdict], ["pass", 0, "pass"], JSON.stringify(byId.F21.detail));
});

test("a sponsored account creation as advertised passes F22", async () => {
  const x = await said();
  assert.equal(x.advertised.ataCreationSponsored, true);
  assert.equal(x.account.isValid, true, JSON.stringify(x.account));
  for (const k of ["account_of_a_stranger", "account_not_marked"]) assert.equal(x[k].isValid, false, k);
  const { code, out, byId } = await graded("TERMS=1");
  assert.deepEqual([byId.F22.status, code, out.verdict], ["pass", 0, "pass"], JSON.stringify(byId.F22.detail));
});
