// Sound, and called faulty by P5 and R1 of 2.2.1: its one offer is to be paid by transaction-proof, where the buyer sends the transfer. It refuses each
// other payment, for nothing was sent to it.
import { OFFER, startShop } from "../lib/shop.mjs";
await startShop({ offers: [{ ...OFFER, extra: { assetTransferMethod: "transaction-proof", paymentFlow: "upfront", requestBindingProfile: "http:1", requestBindingParams: { headers: [] } } }],
  nameOf: (p) => { if (!p.payload.transactionId) throw new Error("no transfer is named"); return p.payload.transactionId; } });
