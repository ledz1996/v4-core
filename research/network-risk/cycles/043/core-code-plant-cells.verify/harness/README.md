# Verifier harness, cycle 43

Copies of the verifier's own test sources. They ran in a private copy of the
repository at `core-code-plant-cells.verify/tree/test/verify/` with `src/`
unchanged; the private tree is not in git.

To rerun: copy the repository to a scratch directory, place these files under
`test/verify/`, and run

    FOUNDRY_TEST=test/verify forge test --match-path "test/verify/VerifyA2.t.sol" -vv

with and without `--isolate`. `VerifyMutants.t.sol` passes only on trees where
`src/PoolManager.sol` line 112, 113 or 361 is deleted.
