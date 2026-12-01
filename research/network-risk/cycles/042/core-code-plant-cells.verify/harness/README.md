Copies of the test files the verifier of cycle 42 wrote under `tree/vtest/`.
The private trees (`tree`, `tree-m*`) are copies of this checkout and are not kept in git.
To rerun: copy `src/`, `test/`, `foundry.toml` and `remappings.txt` into an empty directory, link `lib`,
put these files under `vtest/`, and run `FOUNDRY_TEST=vtest forge test` without `--isolate`.
`FaceUnit1e12Test.test_roundingSkim` is the Arc-shaped rounding round (50 rounds, 999,999,999,999 wei each).
