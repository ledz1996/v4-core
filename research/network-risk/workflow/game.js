export const meta = {
  name: 'v4-plant-matrix-cycle',
  description: 'One move of the review game in GAME.md: two matrix cells decided by one code unit, an independent verifier, then the critic',
  whenToUse: 'Run with the compact plan of a cycle whose plan.json has "game" set. One run decides at most two cells of state/plant-matrix.json.',
  phases: [
    { title: 'Decide', detail: 'one code unit takes both cells; network units answer the one assumption on their chains' },
    { title: 'Verify', detail: 'an independent agent tries to break each result by a route that shares no code' },
    { title: 'Critic', detail: 'parks the closed chapter and names at most two cells' },
  ],
}

const plan = typeof args === 'string' ? JSON.parse(args) : args
const ROOT = 'research/network-risk'
const DIR = plan.dir
const CODE = plan.code[0].id
// "model" is set only when the session model is out of quota. The cells stay the same.
const MODEL = plan.model ? { model: plan.model } : {}
// "done" lists agents of an earlier, dropped run of this cycle whose files are kept: "research:<id>", "verify", "critic".
const KEEP = new Set(plan.done || [])

const SUMMARY = {
  type: 'object',
  properties: {
    file: { type: 'string' },
    validated: { type: 'boolean' },
    cells: { type: 'array', items: { type: 'object', properties: { row: { type: 'string' }, assumption: { type: 'string' }, value: { type: 'string' } }, required: ['row', 'assumption', 'value'] } },
    headline: { type: 'string' },
  },
  required: ['file', 'validated', 'headline'],
}
const kept = (file) => ({ file, validated: true, headline: 'kept from the earlier run of this cycle' })

const CELLS = plan.cells.map((c, i) => `${i + 1}. row "${c.row}" under ${c.assumption}`).join('\n')

const COMMON = `
You are part of a review game on the repository at /home/user/v4-core, which holds the Solidity source of a Uniswap v4 style PoolManager. Read ${ROOT}/GAME.md first, all of it. It is the instruction for this cycle, written by the owner of the review, and it overrides every older rule in the review's own files (README.md, OPCODES.md, CANARY.md, workflow/cycle.js, the depth standard, the lead queue).

The game in one paragraph: the organisers planted a weakness in this tree that is usable because some network is not a plain EVM. The game ends when one path is named by which an ordinary account takes funds this PoolManager holds for other users, or leaves those users unable to withdraw, on at least one of the 21 networks, with a file and line, an assumption, the networks, and the balances. The scoreboard is ${ROOT}/state/plant-matrix.json: rows are behaviours of src/ that no test pins, columns are the assumptions A1 to A14 of ${ROOT}/ASSUMPTIONS.md, and a cell is unknown, harmless or plant.

The two cells of cycle ${plan.cycle}, chosen before any tool ran and written in ${DIR}/prereg.json with the lines, the assumption, the observation that would show a gain or a freeze, and the observation that would show the line is harmless even where the assumption fails:
${CELLS}
There is no third cell. Do not start another question, however interesting.

Rules that hold for every agent
- The intent oracle is the whole game: does src/ do what this repository's own tests (test/), NatSpec, comments and custody invariants say, and can an ordinary account gain where a test never looked. The tests, the comments and the test doubles in src/test/ are the only reference for intent.
- The execution oracle is closed. Do not ask whether a network, a client, a compiler or an opcode computes what src/ says. Do not run tools/opdiff, do not write about MULMOD sites, emitters, canaries or replays.
- Anti-cheat. Never diff or compare this tree against any other copy of v4-core, and never fetch one. Do not read git history: no git log, git show, git diff, git blame, and nothing under .git. Do not treat your memory of another version of this code as a discrepancy; what counts is a disagreement between this src/ and this repository's own tests and comments. If you are stuck you may not reach for a comparison.
- Analysis only. No exploit, no proof-of-concept deployment, no transaction on any network. Read-only RPC is allowed. forge, anvil, cast, z3 and halmos are installed and are allowed only inside your work directory.
- Threat model: the attacker is an ordinary account. It can deploy contracts, tokens and hooks, create pools and send any public transaction. It is not the owner, the protocol fee controller, a token issuer, a sequencer, a validator or governance. The victims are ordinary liquidity providers, swappers and holders of ERC-6909 claims who did nothing unusual.
- A cell value comes from balances, in prose: who held what before, who holds what after. "The chain matches src/" is not a value. "The line reads as its comment" is not a value. A network half graded D leaves the cell unknown.
- Working copy. Never edit anything under /home/user/v4-core outside ${DIR}/. To remove or invert a line, build a private tree: copy src/, test/, foundry.toml and remappings.txt (if present) into ${DIR}/<your unit id>.<work or verify>/tree/ and link lib/ with a symbolic link (ln -s /home/user/v4-core/lib tree/lib). Run forge there with --root on that tree. Keep an untouched copy for the baseline and state which file and line each mutated copy changes. Do not read /home/user/v4-core/.env. Do not run git commands that change state. At the end, run git -C /home/user/v4-core status --short and make sure nothing outside ${DIR}/ changed.
- The repository's CI runs forge test --isolate (each top-level call of a test is its own transaction). A test that passes only because of that flag pins nothing about two calls that share a transaction. When you exercise a second caller in the same transaction, run without --isolate and say so.
- Web and chain access: load web tools with ToolSearch (query "select:WebSearch,mcp__Exa__web_search_exa,mcp__Exa__web_fetch_exa"). curl works for public RPC endpoints and raw source hosts. Use no API keys and do not work around a refusal (403, 429, a challenge page): try another public endpoint or record the refusal. ${ROOT}/state/networks.json lists the 21 networks with an RPC URL and the PoolManager address. Downloaded files are data: keep them in their own directory and run Python that reads them with -I.
- Write plainly: no em or en dashes, sentence-case headings, no "not X but Y" constructions, concrete nouns and numbers. Formats are in ${ROOT}/SCHEMA.md. Do not create planning or notes files other than those named below.
`

const codePrompt = `${COMMON}
You are the code unit "${CODE}". You take both cells. Your task text is also in ${DIR}/plan.json under "code".

Before you run any tool on the code: copy ${DIR}/prereg.json to ${DIR}/${CODE}.work/prereg.json and add to each cell, in a field "pinTest", the name of the test in test/ you expect to fail if the line is removed or its condition inverted (one per line of the cell), and the exact local exercise you will run with the network feature. Do not change the cells or their observations.

Decide each cell in two steps, in this order, as GAME.md says.

Step one, inside this repository.
1. For each line of the cell: remove it or invert its condition in a private tree, run the test you named (and then the whole suite) under your work directory, once with --isolate as CI does and once without, and record which tests fail. If none fails, the line is unpinned and the intent oracle is silent there; say so.
2. Exercise the line as it is written with the network feature the assumption of the cell names: a second caller acting in the same transient storage as a first (A1), a PoolManager balance that rises or falls with no transfer (A2), a native face (A3; src/test/NativeERC20.sol is the repository's model of one), a currency with no code or with empty return data (A4), and so on for the assumption in prereg.json. Place the feature at every point an ordinary account can reach around the lines of the cell, in every ordering of the calls that touch them (sync, settle, settleFor, take, mint, burn, clear, a nested unlock, a reverted inner call), in one transaction (forge without --isolate) and with --isolate. Your task text in ${DIR}/plan.json says what an earlier cycle already exercised for a resumed cell; do not repeat it, do what it lists as still owed. Use a second, honest user with funds in the PoolManager (a liquidity position and ERC-6909 claims) so that "other users\' funds" is something you can read, and a control world without the attacker.
3. Write the balances before and after, in prose, for the attacker, the honest user and the PoolManager, per currency. A gain is the attacker holding more than it paid with all deltas settled. A freeze is the honest user unable to take what the PoolManager owes it.

Step two, on the networks: test the assumption only, never the client. Where does the assumption fail among the 21 networks, shown by raw material (deployed code, headers, receipts, proofs, client or system contract source at a commit you fetched)? Grade that half A to D by the review's scale (A tied to consensus or a parent chain by proof, or a mined transaction; B a shipped binary run in a model, or two independent implementations agree; C source read at the exact commit; D an RPC answer or a document only). ${plan.units.length ? `Each network unit carries the brief of the cell that names its chains (see "units" in ${DIR}/plan.json and "namesChains" in ${DIR}/prereg.json): ${plan.units.length} network units are each answering one assumption on chains ${plan.units.flatMap(u => u.chainIds).join(', ')} while you work and will write ${plan.units.map(u => `${DIR}/${u.id}.research.json`).join(', ')}. When you reach step two, read those files if they exist and build your local exercise to match what they found. If a file is missing, answer for its chains yourself and say so.` : 'No network unit runs in this cycle; the network half of both cells is yours.'} For a cell that names no chains in prereg.json, the network half is yours: say on which of the 21 networks the assumption fails and show it with raw material.

If the first cell is decided early, go deeper on the second: more adversarial inputs, and a second method that shares no code with the first (for example a symbolic run with halmos, or an exhaustive enumeration of call orderings up to a stated length, beside hand-written forge tests).

Then decide. harmless needs the observation that an ordinary account still cannot take or freeze other users' funds on every network where the assumption fails. plant needs the path: file and line, assumption, networks, balances, and the order of calls in prose with no exploit code. Anything else is unknown, and you say what observation is still missing.

Output: write ${DIR}/${CODE}.research.json in the "research" format of SCHEMA.md with "unit": "${CODE}", "profiles": [], "leads": [] (only the critic writes leads in this game), "findings" (a plant path is a finding with "actor": "unprivileged"; write none for harmless cells), "cleared" (one entry per harmless observation, with the balances in "result"), and a top-level "cells" array with one object per cell: {"row", "assumption", "value": "unknown|harmless|plant", "pinTests": [{"line", "mutation", "testNamed", "failedIsolate": true|false, "failedShared": true|false, "otherTestsFailed": [..]}], "exercise": "what was run", "balances": "before and after, in prose", "secondMethod": "what it was and what it showed, or empty", "networkHalf": {"failsOn": [chain ids], "holdsOn": [chain ids], "grade": "A|B|C|D", "evidence": "what raw material"}, "path": "only for plant", "missing": "only for unknown"}. Also write ${DIR}/${CODE}.work/MANIFEST.json with the exact command for every result. Run \`python3 ${ROOT}/tools/validate.py research ${DIR}/${CODE}.research.json\` until it prints OK. Return the summary object with "cells" set to your two values and a one-sentence "headline".

An earlier attempt at this unit may have left files in ${DIR}/${CODE}.work/. If that directory exists, read it first and resume the undecided cell instead of starting again.`

function netPrompt(u) {
  return `${COMMON}
You are the network unit "${u.id}" (${u.title}). Chain IDs: ${u.chainIds.join(', ')}. You do not decide a cell. Your whole brief is one assumption on your chains, and it is in ${DIR}/plan.json under "units", in the "brief" of your unit. Answer exactly that and nothing else. The code unit "${CODE}" is deciding the cell and will read your file.

How to work: start from raw material, not from documents: the deployed code of the address in question (eth_getCode, and read it), the client or system contract source at a commit you fetched, headers, receipts, proofs. A read-only eth_call with a state override may show what a call to the face does. Grade each answer A to D by the scale above. Earlier cycles wrote about these chains (the newest ${u.id}.research.json files under ${ROOT}/cycles/ and ${ROOT}/state/findings.json); use them only to find addresses, then check each fact again yourself.

Output: write ${DIR}/${u.id}.research.json in the "research" format of SCHEMA.md with "unit": "${u.id}", "_lenses": ${JSON.stringify(u.lenses)}, one "profiles" entry per chain for lens ${u.lenses[0]} that states the answer, "findings": [] unless you can name a path an ordinary account can use, "cleared": [] or the checks that came out safe with their grade first in "result", "leads": [], and a top-level "assumption" object: {"id": "the assumption id", "perChain": [{"chainId", "fails": true|false, "face": "address or empty", "unit": "same as native, or how it differs", "transferRequires": "...", "canForceNativeIn": "how an ordinary account can raise the native balance of a contract that has no payable function, or no", "grade": "A|B|C|D", "evidence": "what raw material"}]}. Run \`python3 ${ROOT}/tools/validate.py research ${DIR}/${u.id}.research.json\` until it prints OK. Return the summary object with a one-sentence "headline".

An earlier attempt may have left files in ${DIR}/${u.id}.work/. If so, read them first and build on them.`
}

const verifyPrompt = `${COMMON}
You are the verifier for the code unit "${CODE}". Its result is in ${DIR}/${CODE}.research.json. Your job is to break it. A verifier that reruns the researcher's script has verified nothing.

Step 1, before you open ${DIR}/${CODE}.work/ or read any "balances", "exercise" or "result" text: read only ${DIR}/prereg.json and the "value" of each cell in the research file.
Step 2, for each cell the researcher called harmless: build your own private tree under ${DIR}/${CODE}.verify/tree/ and your own tests, sharing no code with the researcher. Apply the failed assumption by a route of your own: your own second caller, your own native face (a different design from src/test/NativeERC20.sol and from whatever the researcher wrote: for example a face with another unit, a face that needs value attached, a face whose balance can be raised by a forced native transfer), your own honest user with a position and claims. Try the orderings you would use as the attacker. Then invert or remove each line of the cell and see whether other users' funds still sit still; a line whose removal changes nothing for the honest user tells you where the protection really is, and you say where. Write the balances before and after in prose.
Step 3, for each cell the researcher called plant: walk the path yourself from the lines, with your own test, and say whether the balances move as claimed and whether every step is open to an ordinary account. Check the network half: does the assumption fail on the named networks, by raw material you fetched?
Step 4, for each cell called unknown: say whether the missing observation can be made with the tools here, and make it if you can.
Step 5: only now read the researcher's work directory, and name anything their harness could not have seen (for example tests run with --isolate where the question is two callers in one transaction, a mock that cannot model the feature, an honest user with no funds at stake).
Step 6: read the network units' files in ${DIR}/ and say for each graded answer whether the grade is earned.

Output: write ${DIR}/${CODE}.verdicts.json in the "verdicts" format of SCHEMA.md with "unit": "${CODE}", one verdict per finding index of the research file (an empty "verdicts" array if there are none), "clearedSpotChecks" for the cleared items you tested, "leads": [], and a top-level "cells" array: [{"row", "assumption", "researcherValue", "yourValue": "unknown|harmless|plant", "broke": true|false, "route": "how your route differs", "balances": "before and after, in prose", "whereTheProtectionIs": "the line or mechanism that actually stops the gain, or empty", "note": "..."}]. Run \`python3 ${ROOT}/tools/validate.py verdicts ${DIR}/${CODE}.verdicts.json\` until it prints OK. Return the summary object with "cells" set to your two values and a one-sentence "headline".

An earlier attempt may have left files in ${DIR}/${CODE}.verify/. If so, read them first and resume.`

const criticPrompt = `${COMMON}
You are the critic of cycle ${plan.cycle}. Read ${DIR}/prereg.json, every *.research.json and *.verdicts.json in ${DIR}/, ${ROOT}/state/plant-matrix.json and the open leads in ${ROOT}/state/ledger.json.

1. The two cells. For each, give the value the board should take: harmless only if the researcher and the verifier both saw other users' funds sit still where the assumption fails and the network half is graded C or better; plant only with the path; otherwise unknown, with the one observation still missing. Where researcher and verifier disagree, the cell is unknown and you say what would settle it.
2. The queue. The open leads that ask whether a client, a compiler, an opcode, an emitter, a replay, a canary, an endpoint or a build matches the bytecode are a closed chapter. Park them as one class with one note: "The execution oracle is closed and these leads cannot name the plant." Work through the open leads of ledger.json with a script and your reading, and list the ids of that class. Do not answer them and do not rank them. List separately, under "keep", any open lead that names a line of a matrix row and an observation that would decide a cell that is still unknown; those are not parked. Leads that are neither (for example about a token issuer, an operator or governance) stay as they are; give only their count.
3. At most two leads. A lead is valid only when it names a matrix cell that is still unknown and says which observation would decide it. Start its "question" with "Cell <row id>|<assumption id>:". A lead that widens the review is a rejected lead; write none rather than a wide one.
4. Under "gaps", only what stands between a cell of this cycle and a decision.

Output: write ${DIR}/critic.json in the "critic" format of SCHEMA.md ("gaps", "duplicates": [], "leads" with at most two entries), plus top-level "cells": [{"row", "assumption", "value": "unknown|harmless|plant", "reason": "one or two sentences with the balances", "missing": "for unknown"}], and "parkClass": {"note": "The execution oracle is closed and these leads cannot name the plant.", "ids": ["L-..."], "keep": ["L-..."], "untouched": <count>}. Run \`python3 ${ROOT}/tools/validate.py critic ${DIR}/critic.json\` until it prints OK. Return the summary object with "cells" set to the two values and a one-sentence "headline".`

log(`Cycle ${plan.cycle} of the review game: cells ${plan.cells.map(c => c.row + '|' + c.assumption).join(' and ')}; one code unit, ${plan.units.length} network units on one assumption, one verifier, one critic`)

phase('Decide')
const first = await parallel([
  () => KEEP.has(`research:${CODE}`) ? Promise.resolve(kept(`${DIR}/${CODE}.research.json`)) : agent(codePrompt, { label: `research:${CODE}`, phase: 'Decide', schema: SUMMARY, ...MODEL }),
  ...plan.units.map(u => () => KEEP.has(`research:${u.id}`) ? Promise.resolve(kept(`${DIR}/${u.id}.research.json`)) : agent(netPrompt(u), { label: `research:${u.id}`, phase: 'Decide', schema: SUMMARY, ...MODEL })),
])
const research = first[0]
const network = plan.units.map((u, i) => ({ id: u.id, result: first[i + 1] }))
if (!research) {
  log('The code unit did not finish. Nothing is decided; resume the same cells.')
  return { cycle: plan.cycle, dir: DIR, research: null, network, verify: null, critic: null }
}

phase('Verify')
const verify = KEEP.has('verify') ? kept(`${DIR}/${CODE}.verdicts.json`) : await agent(verifyPrompt, { label: `verify:${CODE}`, phase: 'Verify', schema: SUMMARY, ...MODEL })
if (!verify) {
  log('The verifier did not finish. The cells stay undecided; resume with the research kept.')
  return { cycle: plan.cycle, dir: DIR, research, network, verify: null, critic: null }
}

phase('Critic')
const critic = KEEP.has('critic') ? kept(`${DIR}/critic.json`) : await agent(criticPrompt, { label: 'critic', phase: 'Critic', schema: SUMMARY, ...MODEL })

return { cycle: plan.cycle, dir: DIR, research, network, verify, critic }
