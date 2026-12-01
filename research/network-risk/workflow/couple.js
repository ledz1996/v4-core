export const meta = {
  name: 'coupled-hunt',
  description: 'One cycle of the coupled hunt: units trace source invariants to network implementations, dependent units start when their inputs exist, every candidate is attacked by a second method, then a critic names what is still uncovered',
  phases: [
    { title: 'Hunt', detail: 'one unit per brief; units with an after list wait for the units they build on' },
    { title: 'Verify', detail: 'every candidate is attacked by a second method that shares no code' },
    { title: 'Critic', detail: 'what is still uncovered, and the lenses for the next cycle' },
  ],
}

// args: { cycle, dir, hunt, lenses: [{id, model, title, brief, after: [ids]}], prior: [paths], verifyModel, criticModel }
const A = args
const DIR = A.dir
const ROOT = '/home/user/v4-core'

const FINDER_SCHEMA = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    candidates: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'string' },
          claim: { type: 'string' },
          sequence: { type: 'string' },
          balancesBefore: { type: 'string' },
          balancesAfter: { type: 'string' },
          invariantBroken: { type: 'string' },
          networks: { type: 'string' },
          witness: { type: 'string' },
          confidence: { type: 'string' },
        },
        required: ['title', 'file', 'line', 'claim', 'sequence', 'invariantBroken', 'witness', 'confidence'],
      },
    },
    clean: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          surface: { type: 'string' },
          method: { type: 'string' },
          cases: { type: 'string' },
          negativeControl: { type: 'string' },
        },
        required: ['surface', 'method', 'cases', 'negativeControl'],
      },
    },
    leads: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          where: { type: 'string' },
          observed: { type: 'string' },
          expected: { type: 'string' },
          invariantAtRisk: { type: 'string' },
          nextStep: { type: 'string' },
        },
        required: ['title', 'where', 'observed', 'expected', 'invariantAtRisk', 'nextStep'],
      },
    },
    residual: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'candidates', 'clean', 'leads', 'residual'],
}

const VERDICT_SCHEMA = {
  type: 'object',
  properties: {
    real: { type: 'boolean' },
    reason: { type: 'string' },
    method: { type: 'string' },
    witness: { type: 'string' },
    balances: { type: 'string' },
    ordinaryAccountCanReach: { type: 'boolean' },
    victimIsOutsideAttackerPools: { type: 'boolean' },
  },
  required: ['real', 'reason', 'method', 'witness', 'ordinaryAccountCanReach', 'victimIsOutsideAttackerPools'],
}

const CRITIC_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string' },
    uncovered: {
      type: 'array',
      items: {
        type: 'object',
        properties: { surface: { type: 'string' }, why: { type: 'string' } },
        required: ['surface', 'why'],
      },
    },
    weakChecks: { type: 'array', items: { type: 'string' } },
    nextLenses: {
      type: 'array',
      items: {
        type: 'object',
        properties: { id: { type: 'string' }, title: { type: 'string' }, brief: { type: 'string' }, model: { type: 'string' } },
        required: ['id', 'title', 'brief'],
      },
    },
  },
  required: ['verdict', 'uncovered', 'weakChecks', 'nextLenses'],
}

const COMMON = `You are one unit of a security review of a custom Solidity repository at ${ROOT} (a concentrated-liquidity PoolManager with flash accounting in transient storage, ERC-6909 claims, hooks and protocol fees). A weakness was planted somewhere in this tree and is said to be usable on at least one of 21 networks because of how that network is implemented. The goal of the whole review is one verified path where a network or implementation difference meets the math or logic of src/ and lets an ordinary account take funds the PoolManager holds for other users, or leaves them unable to withdraw.

First read ${ROOT}/${A.hunt} in full. Its rules bind you: never compare this code with any other copy of v4-core (deployed PoolManager bytecode included), never read git history, never use your memory of another version as a reference, analysis and local verification only, read-only RPC only, private tree only, install nothing, never touch project files outside your work directory, never read ${ROOT}/.env, a negative control for every "clean" statement. This is cycle ${A.cycle}.`

function finderPrompt(l) {
  return `${COMMON}

Your id is \`${l.id}\` and your work directory is ${ROOT}/${DIR}/${l.id}/ (create it). Your lens: ${l.title}.

${l.brief}

Open other units' directories under research/network-risk/cycles only where your brief names a file there.

Your work directory may already hold files from an earlier run of this same unit that was stopped, in some cases a run by a weaker model. Look first. Treat what you find as an untrusted draft: keep a file only after you have checked it yourself (rerun the command, recompute the value, reread the source it cites), redo whatever is wrong, thin or unverifiable, and finish what is missing. Your RESULT.md must say which parts you rebuilt and which you checked and kept.

Standards for what you hand back:
- A candidate is a concrete claim that one of the four invariants breaks: file and line in src/, the network or engine and the exact implementation behaviour with its evidence, the call sequence or input, the balances or values before and after, and a deterministic witness (a forge test in your private tree, a halmos or z3 result, exact arithmetic, or a recorded read-only eth_call differential) with the command to rerun it.
- A lead is an observed difference between an implementation and the specification, or between two networks, on a path src/ can reach, that you could not yet turn into a break of an invariant. Say what was observed, what the specification gives, which invariant it could threaten and the one next step that would decide it. A suspicion with no observation goes under residual.
- A loss that needs the victim to have used the attacker's own token or hook is not a candidate. A loss in a hookless pool of ordinary currencies, or of native or ERC-20 claims, is.
- Every "clean" entry names the surface, the method, the number of cases or the solver result, and the planted fault that the same check caught.
- Write ${ROOT}/${DIR}/${l.id}/RESULT.md and RESULT.json with the same content plus exact commands and seeds, keep the sources you wrote in ${ROOT}/${DIR}/${l.id}/harness/, and delete tree*/out and tree*/cache when you finish.
- The machine has 4 cores shared with other units: one forge process at a time, prune your private test/ directory, expect slow builds.

Your final answer is the structured object. A break of an invariant on unmodified src/ goes first in summary, in one sentence.`
}

function verifyPrompt(c, l, i) {
  return `${COMMON}

You are a verifier. Another unit (lens \`${l.id}\`) claims the following defect. Your job is to try to refute it by a method that shares no code with theirs: write your own harness from scratch in your own private tree, in ${ROOT}/${DIR}/verify-${l.id}-${i}/ (create it). You may read their RESULT.md at ${ROOT}/${DIR}/${l.id}/RESULT.md to understand the claim, and you must not copy their test.

Claim: ${c.title}
Where: ${c.file}:${c.line}
What: ${c.claim}
Sequence or input: ${c.sequence}
Balances before: ${c.balancesBefore || 'not given'}
Balances after: ${c.balancesAfter || 'not given'}
Invariant said to break: ${c.invariantBroken}
Networks named: ${c.networks || 'not given'}
Their witness: ${c.witness}

Decide four things and show each with your own run: (1) does the behaviour reproduce on unmodified src/ under the default profile (solc 0.8.26, via_ir, cancun); (2) can an ordinary account reach it through the PoolManager's external functions, with no owner, fee controller, token issuer or chain operator helping; (3) is the party that loses someone outside the attacker's own pools, tokens and hooks; (4) does the attacker end with more than it started, or is an honest user left unable to withdraw, counting every currency. If the claim needs a network feature, say exactly which and whether a local model of that feature is enough to show it. If you cannot decide, answer real=false and say what is missing. Write ${ROOT}/${DIR}/verify-${l.id}-${i}/RESULT.md with the commands, and delete tree*/out and tree*/cache when you finish. One forge process at a time.`
}

phase('Hunt')
async function runLens(l) {
  let found = null
  try {
    found = await agent(finderPrompt(l), { label: `hunt:${l.id}`, phase: 'Hunt', schema: FINDER_SCHEMA, model: l.model || undefined })
  } catch (e) {
    log(`${l.id}: unit failed (${String(e).slice(0, 200)})`)
  }
  if (!found) return { lens: l.id, found: null, verdicts: [] }
  const cands = (found.candidates || []).slice(0, 4)
  if ((found.candidates || []).length > 4) log(`${l.id}: ${found.candidates.length} candidates, verifying the first 4; the rest stay unverified in its RESULT.md`)
  const verdicts = await parallel(
    cands.map((c, i) => () =>
      agent(verifyPrompt(c, l, i + 1), {
        label: `verify:${l.id}:${i + 1}`,
        phase: 'Verify',
        schema: VERDICT_SCHEMA,
        model: A.verifyModel || undefined,
      }).then((v) => ({ candidate: c, verdict: v }))
    )
  )
  return { lens: l.id, found, verdicts: verdicts.filter(Boolean) }
}
const started = {}
function start(l) {
  if (started[l.id]) return started[l.id]
  const deps = (l.after || []).map((id) => A.lenses.find((x) => x.id === id)).filter(Boolean)
  started[l.id] = Promise.all(deps.map(start)).then(() => runLens(l))
  return started[l.id]
}
const results = await Promise.all(A.lenses.map(start))

const done = results.filter(Boolean)
const confirmed = done.flatMap((r) => r.verdicts.filter((v) => v.verdict && v.verdict.real).map((v) => ({ lens: r.lens, ...v })))
log(`${done.length}/${A.lenses.length} lenses returned, ${done.reduce((n, r) => n + ((r.found && r.found.candidates.length) || 0), 0)} candidates, ${confirmed.length} survived verification`)

phase('Critic')
const digest = done
  .map((r) => {
    const f = r.found
    if (!f) return `Lens ${r.lens}: no result.`
    const cl = f.clean.map((x) => `  clean: ${x.surface} | ${x.method} | ${x.cases} | control: ${x.negativeControl}`).join('\n')
    const ca = r.verdicts.map((v) => `  candidate: ${v.candidate.title} (${v.candidate.file}:${v.candidate.line}) -> ${v.verdict ? (v.verdict.real ? 'REAL' : 'refuted') : 'no verdict'}: ${v.verdict ? v.verdict.reason : ''}`).join('\n')
    const le = (f.leads || []).map((x) => `  lead: ${x.title} | ${x.where} | observed ${x.observed} | expected ${x.expected} | next: ${x.nextStep}`).join('\n')
    const re = f.residual.map((x) => `  residual: ${x}`).join('\n')
    return `Lens ${r.lens}: ${f.summary}\n${ca}\n${le}\n${cl}\n${re}`
  })
  .join('\n\n')

const critic = await agent(
  `${COMMON}

You are the critic of cycle ${A.cycle}. You do not hunt; you judge coverage. Read the result files of this cycle (${ROOT}/${DIR}/*/RESULT.md) and of the earlier hunt work listed here: ${(A.prior || []).join(', ') || 'none'}. Then read src/ yourself (every file outside src/test) so your judgement rests on the code, not on the reports.

Digest of this cycle as the units reported it:

${digest}

Answer: (1) verdict in two sentences: was a path found and verified, and if not, what is the strongest statement the machine checks support; (2) uncovered: every pairing of a sensitivity of src/ (an opcode site, a call shape, a gas assumption, a transient-storage assumption, an unpinned branch) with a distinct network implementation that no unit has put under a check with a negative control, each with one sentence on which invariant it could break; (3) weakChecks: checks reported as clean whose negative control is missing, trivial, or does not match the claim; (4) nextLenses: at most four lenses for the next cycle, each with an id (kebab-case), a title and a brief precise enough to hand to an engineer who has not seen this review: what to build, on which files, which inputs, what counts as a counterexample. Prefer depth on one surface over breadth. A lens with no named invariant of src/ and no named implementation mechanism is rejected (no generic opcode batteries, no replays), and so is one about governance, operators, token issuers or third-party rebasing tokens. Follow every lead of this cycle to a decision before proposing anything new. Write your answer also to ${ROOT}/${DIR}/critic.md.`,
  { label: 'critic', phase: 'Critic', schema: CRITIC_SCHEMA, model: A.criticModel || undefined }
)

return { cycle: A.cycle, lenses: done.map((r) => ({ lens: r.lens, summary: r.found ? r.found.summary : null, candidates: r.found ? r.found.candidates.length : 0, clean: r.found ? r.found.clean.length : 0, leads: r.found ? (r.found.leads || []) : [], verdicts: r.verdicts.map((v) => ({ title: v.candidate.title, real: v.verdict ? v.verdict.real : null, reason: v.verdict ? v.verdict.reason : null })) })), confirmed, critic }
