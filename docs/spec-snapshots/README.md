# The specification text that the checks quote

Each folder holds files of [x402-foundation/x402](https://github.com/x402-foundation/x402) as they stood at one commit. A normative check quotes
lines of one of them; [check-ids.json](../check-ids.json) names the file, the lines and their hash, and `python3 tools/spec_anchors.py --check --offline`
holds each quote against the text. A folder that a file of [spec-reads](../spec-reads) or a release's record in `evidence/spec-read/` names is never taken
away: what was read between two of them is reckoned again from both.

| commit | its day | in upstream's history | used for |
|---|---|---|---|
| `06279b235a501893a82f545719de3f7ff8a5498a` | 2026-12-28 | ancestor of main: GitHub's compare with main said `identical` on 2026-12-28, for it was main's head | every anchor |
| `0e6e8c55d86b4f14234fb6e49a4052074fb93e57` | 2026-10-15 | not in main: `diverged`, 1108 ahead and 3 behind on 2026-12-28 | the difference that XC-592 reads |

## What the move of 28 December 2026 found

Of 54 quotes, 16 stand at the same lines, 22 have only moved, 6 differ in Markdown alone (a heading instead of a bold line), and
10 have other words. Each of the 10 was read; none asks for another verdict of its check, and one of them for a mend elsewhere:

| check | what changed | what it means for the check |
|---|---|---|
| F2 | a payment on Solana may exceed the amount on Path 2 only; on Path 1 it has to equal it | none: F2 asks that too little is refused, and that stands. Nobody asks yet that too much is refused on Path 1: XC-592 |
| F21 | the amount rule moved out of the sentence into one of its own | none: exactly one matching transfer |
| R2, R8, R9 | section 9 gained a paragraph (a client goes by the code and never by the message) and one error code (the facilitator lacks gas) | none for these three. **But the list of codes that F3a and F15 go by lacked the new one, `invalid_exact_evm_facilitator_insufficient_balance`:** a facilitator that used it was told that the specification doesn't list it. It is in the list now, and a test holds the list against section 9 of this text |
| R30 | an optional member `errorMessage`; a link became plain text | none: `transaction` is described as before |
| P7, R19, R55, C27 | the last sentence of the paragraph names one more thing that a client must not build a payment for: an asset transfer method it doesn't implement | none: they quote the rule on `paymentFlow`, which stands |

**Six more quotes** stand in `src/x402conf/extensions.py`, for the extensions that the catalogue has no check for. Four stand at the same lines, one has moved
(offer-and-receipt), and one has other words: **the app code that a client echoes for `builder-code` stands under `info` now**, as the declared one does. The rule in
`check_builder` reads it there; at the old place it is no echo any more.

This is a reading of the quoted lines alone. The lines that upstream added elsewhere since October are read in XC-592.
A scheduled job (`.github/workflows/spec-drift.yml`) looks each week which quotes stand no more in upstream's main.
