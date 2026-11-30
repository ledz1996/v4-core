export const meta = {
  name: 'v4-network-risk-cycle',
  description: 'One cycle of the PoolManager network risk review: research per network family and per code reading, independent verification, gap critic',
  whenToUse: 'Run with the JSON printed by research/network-risk/tools/plan.py as args. One run is one cycle of the endless review loop.',
  phases: [
    { title: 'Research', detail: 'one agent per network family, plus readers of the source itself' },
    { title: 'Verify', detail: 'an independent agent tries to refute each finding' },
    { title: 'Critic', detail: 'finds gaps and writes leads for the next cycle' },
  ],
}

const plan = typeof args === 'string' ? JSON.parse(args) : args
const ROOT = 'research/network-risk'
const DIR = plan.dir

const SUMMARY = {
  type: 'object',
  properties: {
    file: { type: 'string' },
    validated: { type: 'boolean' },
    findings: { type: 'number' },
    inScope: { type: 'number' },
    headline: { type: 'string' },
  },
  required: ['file', 'validated', 'findings', 'inScope', 'headline'],
}

// "model" in the args runs every agent of the cycle on that model (used when the session model is out of quota).
const MODEL = plan.model ? { model: plan.model } : {}
// The owner of the review narrowed its focus on 2026-11-24. Cycles planned with "focus": "opcodes" carry this paragraph.
const FOCUS = plan.focus === 'opcodes' ? `
Focus of this cycle, set by the owner of the review: the network itself, its opcodes and how its client implements them, and what that does to the arithmetic and the logic of the code in src/. Earlier cycles spent most of their effort on particular tokens and third-party hooks; that is no longer wanted. Do not sweep tokens or hooks, and record a token or hook hazard you happen to meet in one line. Spend the time on: the interpreter and any compiler, bytecode rewriting, code analysis or cache in front of it; the 256 bit integer library and its version; results of MULMOD, ADDMOD, DIV, SDIV, MOD, SMOD, SIGNEXTEND, SAR, SHL, SHR, BYTE, EXP and the comparisons at their edges; JUMP and JUMPI with jump destination analysis; KECCAK256, MCOPY, memory, calldata and return data operations; storage and transient storage semantics; gas rules only where they change what a call returns; and, for each difference or past fault, which line of src/libraries (TickMath, BitMath, FullMath, UnsafeMath, SqrtPriceMath, SwapMath, TickBitmap, Position, LiquidityMath, Pool) or of the settlement code would compute or decide something else because of it. Read ${ROOT}/OPCODES.md first: it holds what is already tested and read (a battery of 185,529 opcode vectors on all 21 networks, the same PoolManager bytecode run under identical state on every network, 99,903 mined swaps checked against the source's math, and readings of several clients) and what is not yet covered. Build on it, use the scripts in ${ROOT}/tools/opdiff (run them only for your own chain ids, and write outputs to your work directory), and do not repeat what it already settles.
` : ''
// The owner asked on 2026-11-30 for a deeper review, not a wider one. This block is the standard every agent works to.
const DEPTH = `
Depth standard, set by the owner of the review on 2026-11-30: go deeper, not wider
1. One question, decided. Before you test anything, write ${DIR}/<your unit id>.work/prereg.json with at most two hypotheses. Each holds: the claim in one sentence; the path from it to other users' funds, by src/ line; the one observation that would show it true; the observation that would show it false; the raw material and the outside check you will use. Add no hypothesis later. If one is settled early, go further into it with more adversarial inputs and a second method that shares no code with the first; do not open a third topic. Routine reruns of the vector battery, the script sets and the mined swap check are not work for this cycle. Read the build string each of your endpoints reports; if it equals the one last recorded, write "build unchanged, no rerun owed" in one line and move on.
2. Raw material first. Start from bytes and records nobody has summarised: the deployed runtime from eth_getCode, block headers, receipts, eth_getProof answers, opcode-level traces, the client's release binary and its source at the exact commit, chain spec and genesis files, EIP texts, the Ethereum project's reference tests. ${ROOT}/OPCODES.md, state/cleared.json and earlier research files are an index of where to look and are not evidence. What you rely on from them you derive again from raw material, or you mark it "inherited from cycle N, not rechecked".
3. Methods a specialist would use. Prefer a bound you can derive and check at its edges to a sample, and when you sample say what the sample cannot show. Check what a node tells you against something it cannot fake: ${ROOT}/tools/opdiff/anchor.py verifies storage words by Merkle proof against the state root of a header and compares that header with a second provider (run its selftest once); recompute a receipts root from the receipts; compare with a root posted on a parent chain. Anything used as a reference needs a second implementation that shares no code with it. Measure your own harness: plant faults, report how many were caught, and name one kind of fault it cannot catch. In cycle 40 five harnesses passed a fault their author had not planted, four of them a carry, a borrow or a wide divisor that random and edge operands reach with a chance near 2^-32. So wherever you test multi-limb arithmetic, build operands directed at every carry and borrow between limbs and at every add-back arm, plant a fault on each, and where a claim is meant for all inputs prove it with a solver in place of a sample. Present here: python3, node, go 1.24, rustc and cargo, gcc, g++, clang, gdb, objdump, readelf, and since 2026-11-30 with the owner's approval forge, cast and anvil 1.5.1 (/usr/local/bin), z3 4.12.6 (z3 on PATH and python3 'import z3') and halmos 0.3.3. Use z3 for bit vector proofs of instruction streams and of bounds, halmos for symbolic checks of the Solidity libraries, and forge to compile and run test contracts you write under your own work directory (pass --root or --out and --cache-path so nothing is written outside it; never leave a change in /home/user/v4-core/snapshots, test, src or foundry.toml, and run git -C /home/user/v4-core status --short before you finish to confirm). anvil may run as a local chain for your own tests only. Not installed, and not to be installed by you: hevm, echidna, capstone, unicorn, ghidra, qemu. Where one of them would settle what the tools present cannot, add a lead of one line that names the tool and the command; the owner decides. Known traps: rpc.hyperliquid.xyz/evm and rpc.hypurrscan.io answer a past block tag from the newest state without an error, so treat any historical read from them as a head read; an endpoint whose web3_clientVersion changes within your session cannot serve as the gate for 'build unchanged'; grade [A] has so far meant a root that two or more operators serve at or below the finalized tag or one that chains to a root on Ethereum, and no consensus signature has been verified, so say which of the two you mean.
4. A check that is neither this review nor its owner. Every finding and every cleared item says what, other than this review's scripts and reading, shows it is right. Accepted: a state or receipts root signed by the network's consensus and matched by proof; a mined transaction through the path; agreement of two client implementations that share no code; a result fixed in the Ethereum project's reference tests or execution specification; a value posted on a parent chain; a published checksum or signature of a binary. Grade each item and put the grade first in its "result" (for a finding, first in "impact"): [A] tied to consensus or a parent chain by proof, or a mined transaction through the path; [B] the shipped binary run in a model, or two independent implementations agree; [C] source read at the exact commit; [D] an RPC answer or a document only. A result whose only support is this review's own reference interpreter (tools/opdiff/pyevm.py, v4math.py) is [D] unless ${ROOT}/state/reference-oracle.json lists the opcodes involved as passed against outside tests.
5. A stranger can rerun it. Write ${DIR}/<your unit id>.work/MANIFEST.json: for each result the exact command, the seed, the endpoint with the build string it reported, the block number and hash, and the sha256 of every input and output file.
6. Defence. For every hazard and every item you could not close, name the action that removes or bounds it for the deployer: a check to run at deployment, a transaction for the deployer to send with the value it must read back, a monitor with its threshold, or a network to hold back. Send nothing yourself.
`
const COMMON = `
You are part of a defensive security review. The repository at /home/user/v4-core holds the Solidity source of a Uniswap v4 style PoolManager. This build is a CTF variant that will be deployed to 21 EVM networks. The organisers say a weakness has been planted that is really usable on at least one of those networks, and that it follows from how that network differs from Ethereum (opcodes, precompiles, system contracts, the node's own source, known network weaknesses). The review must find it, and every other path like it, so it can be closed before deployment. Analysis only: do not write exploit code or proof-of-concept contracts, and do not send transactions. Read-only JSON-RPC calls (eth_call including the "from" field and state overrides, eth_getCode, eth_getStorageAt, eth_getBlockByNumber, debug_traceCall where the endpoint allows it) are fine and encouraged.

Threat model
- The attacker is an ordinary account. It can deploy contracts, tokens and hooks, create pools, and send any transaction the network accepts from the public. It holds no role: it is not the PoolManager owner or fee controller, not a token issuer or admin, not a sequencer, validator, block builder or bridge signer, and it controls no governance vote.
- The victims are ordinary users: liquidity providers, swappers and holders of ERC-6909 claims, above all those in pools that use no attacker-made hook and no attacker-made token.
- In scope: the attacker takes funds held by the PoolManager that belong to others, or leaves others unable to withdraw. Record hazards that need a privileged party only briefly, with the right "actor" value, and spend your time on the unprivileged ones.

Ground rules
- Read the code in this repository as it is written. Treat every line as unreviewed and do not trust your memory of Uniswap v4. Never diff or compare this code against upstream v4-core or any other copy; the owner of this review has ruled that out. Judge behaviour from the text in src/ and lib/solmate (checked out; the other lib/ submodules are empty and not needed by src/). The repository's own tests were run on 2026-11-30 with forge test --isolate: 597 of 598 pass, the one failure is a test bound in test/libraries/TickMath.t.sol, and all 92 gas snapshots are reproduced (cycles/040/own-check.work/RESULT.json). Do not install anything.
- Evidence: every chain fact needs a source URL you fetched in this session (official docs, specs, improvement proposals, client source, explorers) or an on-chain query you ran, with the result. Every code claim needs a file:line in this repo that you read. Never invent a URL. If something may postdate your training data, look it up. Name any link in the reasoning you could not confirm.
- Tools: load web tools with ToolSearch (query "select:WebSearch,mcp__Exa__web_search_exa,mcp__Exa__web_fetch_exa"). curl works for public RPC endpoints, docs sites and raw.githubusercontent.com (use it to read node client source). The GitHub API and git clone of other repositories are not available.
- Do not edit anything outside ${DIR}/. Do not run git commands that change state. Do not create notes or planning files other than the two the depth standard asks for.
${FOCUS}${DEPTH}- Read first: ${ROOT}/ASSUMPTIONS.md (threat model, what the code assumes about the chain, and the list P1 to P8 of what an ordinary caller can make the PoolManager do), ${ROOT}/SCHEMA.md (output format, the "actor" field, severity scale, prose style), ${ROOT}/state/networks.json (the 21 networks with PoolManager address, a working RPC URL and facts read from chain), ${ROOT}/state/findings.json and ${ROOT}/state/cleared.json (what earlier cycles established; filter by your chain IDs, build on it, and do not repeat it), and the "criticNotes" in ${ROOT}/state/ledger.json.
`

function researchPrompt(u) {
  const leads = u.leadIds && u.leadIds.length ? `Open leads assigned to you (look them up by id in ${ROOT}/state/ledger.json and answer each in "leadResults"; leads that only concern privileged actors can be answered in one line): ${u.leadIds.join(', ')}.` : ''
  const recheck = u.recheckIds && u.recheckIds.length ? `Findings still unsettled for your networks (settle them: re-report with "ref" set to the id and better evidence, or explain in "cleared" why they fail): ${u.recheckIds.join(', ')}.` : ''
  return `${COMMON}
Your unit: "${u.id}" (${u.title}). Chain IDs: ${u.chainIds.join(', ')}. Lenses: ${u.lenses.join(', ')} (definitions in ${ROOT}/state/ledger.json under "lenses").

Work for this cycle: open ${DIR}/plan.json and find your unit under "units". If it has a "brief", that is your whole assignment: "specialist" says what a top specialist would do here that routine reruns do not, "question" is what you must decide, "raw" is the material to start from, "methods" the tools, and "outside" the check that is neither this review nor its owner. Your two hypotheses come from "question". If the unit has no "brief", do the entries of its "angles" list in order.
${leads}
${recheck}

How to work
- Earlier cycles profiled these networks. Use the newest *.research.json for your unit in ${ROOT}/cycles/ to learn where things are, then leave it: your evidence starts from raw material. Where a unit has several chains, spend the most time where the outside check is weakest today.
- An answer of "no difference found" is worth little unless you can say which fault would have shown up and which would not. Say it.
- For every difference you find, open the code path in src/ that meets it and decide: hazard, cleared, or lead. A hazard is in scope only if an ordinary account can trigger it against other users' funds.
- When a call from the PoolManager to a special address does not revert, find out exactly what it did (read the contract or client source, trace the call) and whether the caller ends up owing the PoolManager the full value that left.
- Be concrete about amounts and order of calls in "mechanism", in prose, without code.
- Put every check that came out safe in "cleared" with the reason and the evidence, so later cycles do not redo it. Put what you could not close in "leads".

Output: write ${DIR}/${u.id}.research.json in the "research" format from SCHEMA.md with "unit": "${u.id}" and "_lenses": ${JSON.stringify(u.lenses)}. Every finding needs "actor". Include one "profiles" entry for every (chainId, lens) pair assigned, holding only what is new compared with earlier cycles (an empty "deltas" list is fine when nothing is new). Add a top-level "depth" object: {"hypotheses": the two from prereg.json with "outcome" true, false or undecided for each, "grades": how many items you graded A, B, C and D, "cannotShow": what your method could not have detected, "defence": the deployer actions}. Run \`python3 ${ROOT}/tools/validate.py research ${DIR}/${u.id}.research.json\` and fix the file until it prints OK. Return the summary object: file path, whether validation passed, number of findings, number of findings with actor "unprivileged", and one sentence naming the most serious in-scope finding or saying there is none.`
}

function codePrompt(c) {
  return `${COMMON}
Your unit: "${c.id}". It is either a reading of the source itself (ids starting with core-code) or a question that cuts across networks (ids starting with theme). Either way the goal is a path by which an ordinary account takes or locks other users\' funds, on any of the 21 networks or on all of them.

Task: open ${DIR}/plan.json, find your unit under "code" and do what its "task" says.

How to work
- The task text names the question, the raw material, the methods and the outside check. Your two hypotheses come from it. Where the task lists more tasks than one sitting can finish to the depth standard, do the first ones fully and list the rest as not done; a task half done to look complete is worth less than one finished.
- Read the actual lines, including assembly, constants, masks, casts, unchecked blocks and comparison operators. Recompute constants and do the arithmetic by hand or with python3 where a number matters.
- For a theme, work network by network through all 21 entries of networks.json, read node client source where documentation is not decisive, test on chain with read-only calls where a test exists, and say for each network whether the answer is yes, no or unknown and on what evidence.
- The tests in test/ show intended behaviour; use them to learn intent and note where source and tests disagree.
- For anything that looks wrong, work out whether it lets an ordinary account take or lock funds, on which networks, and whether a network property is needed (see ASSUMPTIONS.md and networks.json).
- Report only what the text supports. Something that looks unusual but is safe goes in "cleared" with the reason.

Output: write ${DIR}/${c.id}.research.json in the "research" format from SCHEMA.md with "unit": "${c.id}" and "profiles": []. Add the top-level "depth" object described in the depth standard: {"hypotheses": [...with "outcome"], "grades": {"A": n, "B": n, "C": n, "D": n}, "cannotShow": "...", "defence": [...]}. Every finding needs "actor". Use "chainIds" for the networks affected (all 21 chain IDs from networks.json when the issue does not depend on the chain), lens "L1" for pure code issues unless another fits better, and "sources" entries of the form {"url": "src/File.sol:line", "supports": "..."} when the evidence is the code. Run \`python3 ${ROOT}/tools/validate.py research ${DIR}/${c.id}.research.json\` until it prints OK. Return the summary object.`
}

function verifyPrompt(id) {
  return `${COMMON}
You are the independent verifier for unit "${id}". Another agent wrote ${DIR}/${id}.research.json. Your job is replication, not review. A second reading of the same scripts by the same kind of reader adds little. A result reached again from raw material by another route adds a lot. You have no stake in the unit being right or wrong. Items 1 and 5 of the depth standard apply to you with ${DIR}/${id}.verify/ as your directory and replication.json in place of prereg.json.

Step 1, before you open the unit's work directory or read any "result" text: read only its prereg.json and the "check" texts of its "cleared" list and the titles of its findings. Pick the three results where a mistake would cost other users the most. For each, write into ${DIR}/${id}.verify/replication.json what you expect to observe and the route you will take. The route must share no code with the researcher's and, where it can, no endpoint: another provider, the binary of the other CPU architecture, the source where they used the binary or the binary where they used the source, a Merkle proof (${ROOT}/tools/opdiff/anchor.py) where they used an RPC answer, the Ethereum project's reference tests where they used this review's interpreter.
Step 2: carry out the three replications. Only then open the researcher's work and compare. A replication that disagrees is the most valuable thing you can produce: add it to "leads" with priority high and say which side you believe and why.
Step 3: test the harness the researcher leaned on most. Plant one fault of your own choosing, different from theirs, in an in-memory copy of the input or of the routine under test, and report whether their check catches it.
Step 4: audit the grades. For each item graded [A] or [B], is the outside check really outside? Not outside: this review's interpreter checked against itself, one node answering twice, two providers in front of one backend, a model whose only test is faults its author planted. Regrade those and list every regrade in "corrections" or in the note of a spot check.
Step 5: for every entry in "findings":
1. Fact check. Fetch the cited sources and read what they say. Look for a primary source that contradicts the claim. Where the claim can be tested on chain, run the read-only query yourself, against another provider than the researcher used where one exists.
2. Code check. Open the cited lines in src/ and trace the path yourself. Look for a guard the finding missed (for example the msg.value check in _settle, the synced-currency check in collectProtocolFees, the delta count check at the end of unlock, the int128 casts, the return data checks in Hooks and Currency).
3. Actor check. Is "actor" right? Could an ordinary account really do every step, and are the victims users who did nothing unusual?
4. Severity by the scale in SCHEMA.md.
5. Verdict: "confirmed" only when the chain fact and the code path both hold under your own reading. "plausible" when the mechanism is sound but a link is unconfirmed; say which. "refuted" when a primary source or the code contradicts it; say what. If the actor is wrong, say so in "corrections" starting with "actor: <correct value>".

Output: write ${DIR}/${id}.verdicts.json in the "verdicts" format from SCHEMA.md with "unit": "${id}", one verdict per finding index (an empty "verdicts" array if there are no findings), the three replications as "clearedSpotChecks" (each note says the route you took, what you observed, the grade you give the item and whether the researcher's result agrees), and a top-level "replication" object: {"disagreements": n, "faultPlanted": "...", "faultCaught": true or false, "regrades": [...]}. Run \`python3 ${ROOT}/tools/validate.py verdicts ${DIR}/${id}.verdicts.json\` until it prints OK. Return the summary object; "findings" is the number confirmed, "inScope" the number confirmed with an unprivileged actor, and the headline names the strongest confirmed in-scope finding or says none survived, and says whether any replication disagreed.`
}

// A cycle that lost agents to an outage is finished with a second run: "done" lists what to keep.
const keepR = new Set((plan.done && plan.done.research) || [])
const keepV = new Set((plan.done && plan.done.verify) || [])
const kept = (id, kind) => ({ file: `${DIR}/${id}.${kind}.json`, validated: true, findings: -1, inScope: -1, headline: 'kept from the earlier run of this cycle' })
const RESUME = `
An earlier attempt at this unit may have left scripts and raw data in ${DIR}/<unit id>.work/. If that directory exists, read what is there first and build on it instead of collecting the same data again.`

const jobs = [
  ...plan.units.map(u => ({ id: u.id, prompt: researchPrompt(u) + RESUME })),
  ...plan.code.map(c => ({ id: c.id, prompt: codePrompt(c) + RESUME })),
]
log(`Cycle ${plan.cycle}: ${plan.units.length} network units, ${plan.code.length} code readings, each followed by a verifier, then one critic (${jobs.length * 2 + 1 - keepR.size - keepV.size} agents to run)`)

const results = await pipeline(
  jobs,
  j => keepR.has(j.id) ? kept(j.id, 'research') : agent(j.prompt, { label: `research:${j.id}`, phase: 'Research', schema: SUMMARY, ...MODEL }),
  (r, j) => (keepV.has(j.id) ? Promise.resolve(kept(j.id, 'verdicts')) : agent(verifyPrompt(j.id), { label: `verify:${j.id}`, phase: 'Verify', schema: SUMMARY, ...MODEL }))
    .then(v => ({ id: j.id, research: r, verify: v })),
)

const done = results.filter(Boolean)
const dropped = jobs.filter(j => !done.find(d => d.id === j.id)).map(j => j.id)
if (dropped.length) log(`Units that did not finish and are not covered this cycle: ${dropped.join(', ')}`)

phase('Critic')
const critic = await agent(`${COMMON}
You are the critic for cycle ${plan.cycle}. Read every *.research.json and *.verdicts.json in ${DIR}/, plus ${ROOT}/state/ledger.json.
Units that failed to produce output this cycle: ${dropped.length ? dropped.join(', ') : 'none'}.

The owner wants depth, not width. Earlier critics widened the review each cycle, and the queue now holds about 600 open leads. Your output decides what the next cycle does, and each lead you write costs a day of work, so write few and make each one decisive. Items 1, 5 and 6 of the depth standard do not apply to you; your working files go in ${DIR}/.

1. Evidence table. For each of the 21 networks and for each of the assumptions in ASSUMPTIONS.md that pool funds rest on (A1 transient storage, A2 balances, A3 native asset, A4 token calls, A8 caller identity, A9 gas, A10 opcodes and arithmetic), give the best grade any cycle has reached, [A] to [D] as the depth standard defines them, and name the item that earns it. Take grades from this cycle's files; for earlier cycles grade the item yourself from its text in state/cleared.json. Write the table to ${DIR}/evidence-matrix.json as {"<chainId>": {"A1": {"grade": "B", "item": "...", "cycle": n}, ...}}. The cells that matter are those at C or D where an ordinary account can reach the code and the result reaches the shared balance.
2. Circularity. Name results whose check was not outside: this review's interpreter checked against itself, one node asked twice, two providers in front of one backend, a model tested only by faults its author planted. Put each under "gaps".
3. Prune. From the open leads in ledger.json, name up to forty that cannot end in a finding an ordinary account can use, or that only repeat another: faults in one of several clients that the others would reject, questions only an operator can answer, reruns with no build change, dated leads that duplicate one another. List them under "duplicates" as {"titles": ["L-...", "L-..."], "note": "close: the reason in one line"}.
4. At most six leads. Each is one question and says in its text: the observation that decides it, the raw material to start from, the outside check, and which cell of the table it would lift to which grade. No lead may be a rerun. Mark "high" only a lead that could end in an in-scope critical or high finding.
5. Unsettled: findings left "plausible", and the single fact that would settle each, under "gaps".
6. Stop conditions. Say for which networks nothing more can be learned without a transaction, a tool that is not installed, or information only the operator has, and write for each the one request to make of the deployer or the operator. Put these under "gaps" with the text starting "stop:".

${plan.done ? `A critic file from an earlier, partial run of this cycle exists at ${DIR}/critic.json. Read it first. Keep every lead, gap and duplicate in it that is still open, remove what the files written since then have settled, and add what those files show. The result replaces the old file.

` : ''}Output: write ${DIR}/critic.json in the "critic" format from SCHEMA.md. Run \`python3 ${ROOT}/tools/validate.py critic ${DIR}/critic.json\` until it prints OK. Return the summary object; "findings" is the number of leads, "inScope" the number marked high, and the headline is the most important lead and the number of leads you propose to close.`,
  { label: 'critic', phase: 'Critic', schema: SUMMARY, ...MODEL })

return { cycle: plan.cycle, dir: DIR, units: done, dropped, critic }
