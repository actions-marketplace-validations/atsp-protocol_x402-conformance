// Sound, and called faulty by C2 of 1.7.1 to 2.2.0: one offer in the list has a broken amount, and it signs nothing from that list. The stock x402 client does so too.
import { run } from "../lib/client.mjs";
await run({ wholeList: true });
