// npm test: every test file with node's own runner, then the ones that vitest runs. `npm test -- --run test/x.test.ts` runs the files that are named and no
// other one; a name that is no test file ends with 2. `--list` says what would run, and runs nothing.
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const run = (command, args) => { const r = spawnSync(command, args, { cwd: here, stdio: "inherit" }); if (r.status !== 0) process.exit(r.status ?? 1); };
const named = process.argv.slice(2).filter((a) => a !== "--run" && a !== "--list");
const files = named.map((n) => n.match(/^(?:\.\/)?test\/([\w-]+)\.test\.ts$/)?.[1] ?? "").map((n) => `dist/test/${n}.test.js`);
const wrong = named.filter((_, i) => !existsSync(here + files[i]));
if (wrong.length) { console.error(`npm test: no such test file: ${wrong.join(", ")}`); process.exit(2); }
const all = () => readdirSync(here + "dist/test").filter((f) => f.endsWith(".test.js")).sort().map((f) => `dist/test/${f}`);
const chosen = named.length ? files : all();
if (process.argv.includes("--list")) { console.log([...chosen, ...(named.length ? [] : ["vitest"])].join("\n")); process.exit(0); }
run(process.execPath, ["--test", "--test-reporter=spec", ...chosen]);
if (!named.length) run(process.execPath, [here + "node_modules/vitest/vitest.mjs", "run", "--config", "vitest.config.mjs", "--passWithNoTests"]);
