- XC-458: R18 failed a shop that keeps an unsure payment open with another status than 409. The answer to `/settle` was lost, the shop asks again, hears "duplicate", refuses, names the payment and offers nothing new:
  that passes now behind any refusal but 402, such as 503 with `Retry-After`. A shop that names nothing, offers anew behind a 402 or never asks `/settle` again fails as before. In 2.1.0, 2.2.0 and 2.2.1 (K98).
- XC-152, XC-153, XC-350: C7, C8 and C10 failed a client that sent no payment, and said in the same line that nothing was graded. They say `unsupported` now, as C4, C11 and C13 to C19 do. C2 fails such a client as before, and C1 one that hands the 402 on. In 1.7.1 to
  2.2.1 (K99; C10 since 2.0.0).
- XC-479: the list of known faults names a fault as soon as its mend is in the repository, and says that no release carries it yet.
- XC-171: a public run by arrangement takes the name that a hosted service gives its own version, such as `beta-2026-12-26`, exactly as its row has it.
