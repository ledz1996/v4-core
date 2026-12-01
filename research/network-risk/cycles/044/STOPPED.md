# Cycle 44 was stopped before its verifier and critic ran

On 2026-12-01 the owner replaced the review game with a counterexample hunt (see `../045/HUNT.md`). Cycle 44 was stopped at that point and is not merged into the ledger or the matrix.

What it had finished and what stays usable:

- `stablecoin-l1.research.json`: Arc's lowest base fee. The `minBaseFee` of the ProtocolConfig contract at `0x3600000000000000000000000000000000000001` is 20,000,000,000 wei per gas by storage proof at two blocks (grade A). Only the controller, the owner or the proxy admin can change it. One round of the Arc rounding moves 999,999,999,999 wei and would need a base fee under about 17,241,379 wei per gas to pay, so it costs about 1,160 times what it takes.
- `ethereum-reference.research.json` and `core-code-plant-cells.research.json`: written by the units, not verified and not criticised.

The two cells stay as cycle 43 left them: `settle-subtraction|A3` unknown and `unlock-close|A2` unknown.
