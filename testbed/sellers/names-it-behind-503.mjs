// Sound, and called faulty by R18 of 2.2.1: it can't look at the chain, so on "duplicate" it answers 503 with Retry-After, names the payment and serves nothing. A payment that was sold already gets 409.
import { startShop } from "../lib/shop.mjs";
await startShop({ late: "refused", open: 503 });
