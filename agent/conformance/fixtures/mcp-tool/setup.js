// A fixture of the adoption kit: how the tool's server is served, and who settles its payments.
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { HTTPFacilitatorClient, x402ResourceServer } from "@x402/core/server";
import { ExactEvmScheme } from "@x402/evm/exact/server";
import express from "express";
import { randomBytes } from "node:crypto";
import { writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { generatePrivateKey, privateKeyToAddress } from "viem/accounts";

/** Your own address, when you give it. Without it a key is made at each start and kept in a file that only you can read. */
function payTo() {
  if (process.env.PAY_TO_EVM) return process.env.PAY_TO_EVM;
  const key = generatePrivateKey(), address = privateKeyToAddress(key), file = join(tmpdir(), `x402-pay-to-${randomBytes(8).toString("hex")}.key`);
  writeFileSync(file, key, { mode: 0o600, flag: "wx" });
  console.error(`pay-to: ${address}, a new address made for this run. Its key is in ${file}. To be paid at your own address, set PAY_TO_EVM=<your address>.`);
  return address;
}

/** The shop and what a call costs. It asks the facilitator once, which has to answer by then. */
export async function payments(url, { price, network }) {
  const shop = new x402ResourceServer(new HTTPFacilitatorClient({ url })).register(network, new ExactEvmScheme());
  await shop.initialize();
  return { shop, accepts: await shop.buildPaymentRequirements({ scheme: "exact", network, price, payTo: payTo() }) };
}

/** Each request gets a server of its own: nothing is kept between two. */
export function listen(newServer, port, path) {
  const app = express().use(express.json());
  app.post(path, async (q, r) => {
    const server = newServer(), transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined });
    r.on("close", () => server.close());
    await server.connect(transport);
    await transport.handleRequest(q, r, q.body);
  });
  app.listen(port, "127.0.0.1");
}
