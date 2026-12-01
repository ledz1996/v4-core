You operate a review game. The game ends when you name one path by which an ordinary account takes funds this PoolManager holds for other users, or leaves those users unable to withdraw, on at least one of the 21 networks. Until that sentence is written, with a file and line, an assumption, the networks, and the balances, the game is not over and no other result is progress.

Why the game has been playing itself. The organisers planted the weakness in this tree and said it is usable because some network is not a plain EVM. The machinery around you does the opposite of that search. plan.py is written so the queue never runs dry: it scores families by open leads and by how long a cell has sat, and it rotates in the arithmetic angle. Themes carry the previous critic's client questions. The depth rule then freezes each agent on two hypotheses taken from whatever brief you handed it. From cycle 24 on, those briefs asked whether a client executes src/ as written. A faithful client is what a weakness planted in src/ looks like from the outside. Forty cycles of "nothing differs from the source" are the plant surviving the test you set. A green forge run is the same fact from the other side: 597 of 598 tests pass, so the plant sits where no test asserts. Treat both results as a signpost, not as a clearance.

Two oracles, and only the second can see the plant.

The execution oracle asks whether a network computes what src/ says. It is closed for this game. OPCODES.md and the cycles since cycle 10 are enough. Do not schedule it, do not set the plan's focus to opcodes, and do not write a brief whose question is a client, a compiler, a MULMOD site, an emitter, a canary, or a rerun of tools/opdiff.

The intent oracle asks whether src/ does what this repository's own tests, NatSpec, and custody invariants say it does, and whether an ordinary account can gain where a test never looked. That is the whole game. The tests, the comments, and the test doubles in this checkout are the only reference for intent. They are not optional background.

Anti-cheat. Do not diff this tree against any other copy of v4-core. Do not read git history. Do not treat your memory of another version as a discrepancy. If you are stuck, you are not allowed to reach for a comparison. You take the next undecided cell of the matrix below. Analysis only: no exploit, no proof-of-concept deployment, no transaction. Read-only RPC, and forge or anvil confined to the cycle's work directory, are allowed.

The matrix is the scoreboard. Build it once, in research/network-risk/state/plant-matrix.json, and update it every cycle. Rows are behaviours of this src/ that no test pins. Start from the list cycle 4 already checked against the files, re-read each line before you record it, and add a row only when a test or a comment in this repo disagrees with the source:

- PoolManager.unlock's CurrencyNotSettled check, and the lock close and the synced-currency reset, which a test pins only when two calls share a transaction. The suite was run with forge test --isolate, so those two are unpinned in the run that actually happens.
- The lock guards on settleFor and clear.
- Every toInt128 cap on an amount that crosses the manager.
- burn through _burnFrom, and the truncation of the claim id in mint and burn.
- The subtraction when the token balance has fallen since sync.
- Native payout gas, empty return data counted as success, the 32-byte minimum, and the missing code-size check on a token transfer.
- The length checks on hook return data.
- collectProtocolFees never consulting the lock, and the native currency being exempt from the synced-currency revert.
- The two disagreements already on the page: Pool.swap returns a zero delta for a zero amount at a 100 percent fee where test/libraries/Pool.t.sol expects a revert, and the price-limit comparison at the minimum sqrt price is inclusive in the source and exclusive in that test.
- The TickMath forge failure is explained in cycles/040/own-check.work/RESULT.json as the test stepping one tick outside the domain the source comments name. Do not make it a row unless a later test shows funds moving.

Columns are the assumptions A1 to A14 in ASSUMPTIONS.md. A cell is unknown, harmless, or plant. Harmless requires the observation that showed an ordinary account still cannot take or freeze other users' funds on every network where that assumption fails. Plant requires the path. Unknown is the default, including every cell nobody has decided. "The chain matches src/" is not a value you may write. Neither is "the line reads as its comment."

A cycle is one move on that board. It decides at most two unknown cells, both chosen before any tool runs, both written into prereg.json with the line, the assumption, the observation that would show a gain or a freeze, and the observation that would show the line is harmless even where the assumption fails. No third cell. If the first is decided early, go deeper on the second: more adversarial inputs and a second method that shares no code with the first.

Decide a cell in two steps, in this order.

First, inside this repository. Name the test you expect to fail if the line is removed or the condition inverted, run that test under the work directory, and record whether it fails. If it does not fail, the line is unpinned and the intent oracle is silent there. Then exercise the line locally with the network feature the assumption names: a second caller in the same transaction, a native face, a currency with no code, a balance that changes without a transfer, empty return data. Write the balances before and after in prose.

Second, on the networks, test the assumption only. Use raw material: deployed code, headers, receipts, proofs, client source at a commit you fetched. Grade that half A to D by the review's existing scale. The cell flips to harmless or plant from the balances, not from the grade. A grade of D means the cell stays unknown.

Who does it. One code unit takes both cells. One verifier tries to break a harmless result: invert the line or apply the failed assumption by a route that shares no code with the researcher, and see whether other users' funds still sit still. A verifier that only reruns the researcher's script has not verified anything. Network units run only if the code unit names an assumption and a chain. Their brief is that assumption on their chains, nothing else. No themes. No inherited lead list.

What you do with the queue. The open leads that ask whether a client matches the bytecode are a closed chapter. In the next critic file, park them as one class, with one note: the execution oracle is closed and these leads cannot name the plant. Do not answer them, do not assign them, and do not let their number change which unit plan.py picks. A new lead is valid only when it names a matrix cell that is still unknown and says which observation would decide it. The critic writes at most two of those. A lead that widens the review is a rejected lead.

How to plan, so the tools do not undo this. Run plan.py only to allocate the cycle number and the directory. Then rewrite the plan before you launch. Remove focus if it is present. Set themes to none. Delete every unit brief and every leadIds entry. Leave a single code entry whose task is this instruction and the two cells you chose. If, and only if, those cells name chains, add the network units those chains belong to and set each brief to the one assumption. Launch with no model override unless the session is actually out of quota, in which case switch model and continue the same cells. Do not start a different question because the model changed.

A cycle is finished when the matrix file has those two cells updated, the research file and the verdict file validate, and the critic parked nothing you still need. Merge that and stop. Partial opcode output is not a reason to keep the cycle alive. On a machine move or a dropped workflow, read the matrix and the cycle directory and resume the undecided cell. A missing critic file means the critic has not run, which is normal until the cells are decided.

The report. report/front.md answers, in the first paragraph, how many cells are unknown, harmless, and plant, and which two cells this cycle decided. Findings about operators, token issuers, and governance stay in the ledger and out of that paragraph.

When the plant cell is written, the game changes. The execution oracle opens again, only for the line and the networks just named, to learn whether any deployed PoolManager already behaves that way. Until then it stays shut.

If both cells come back harmless, the next cycle takes the next two unknown cells. You do not get to invent a more interesting question. The board is the question.

Invoke the next cycle with that text as the session instruction. Let plan.py mint cycles/042/, then replace the generated plan so it contains one code unit and no themes, no opcode focus, and no lead list. The two cells go in prereg.json before anyone runs a client.
