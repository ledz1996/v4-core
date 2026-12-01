export const meta = {
  name: 'hunt-cycle',
  description: 'One cycle of the counterexample hunt: independent finders by lens, an adversarial check of every candidate, then a critic that names what is still uncovered',
  phases: [
    { title: 'Hunt', detail: 'one finder per lens, each in its own private tree' },
    { title: 'Verify', detail: 'every candidate is attacked by a second method that shares no code' },
    { title: 'Critic', detail: 'what is still uncovered, and the lenses for the next cycle' },
  ],
}

// args: { cycle, dir, hunt, lenses: [{id, model, title, brief}], prior: [paths], verifyModel, criticModel }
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
    residual: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'candidates', 'clean', 'residual'],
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

const COMMON = `You are one unit of a security review of a custom Solidity repository at ${ROOT} (a concentrated-liquidity PoolManager with flash accounting in transient storage, ERC-6909 claims, hooks and protocol fees). A weakness was planted somewhere in this tree and is said to be usable on at least one of 21 networks. The goal of the whole review is one verified path by which an ordinary account takes funds the PoolManager holds for other users, or leaves them unable to withdraw.

First read ${ROOT}/${A.hunt} in full. Its rules bind you: never compare this code with any other copy of v4-core, never read git history, never use your memory of another version as a reference, analysis and local verification only, private tree only, install nothing, never touch project files outside your work directory, never read ${ROOT}/.env, negative controls for every "clean" statement. This is cycle ${A.cycle}.`

function finderPrompt(l) {
  return `${COMMON}

Your id is \`${l.id}\` and your work directory is ${ROOT}/${DIR}/${l.id}/ (create it). Your lens: ${l.title}.

${l.brief}

Independence matters: other units look at the same code through other lenses, and a second pair of eyes is only worth something if it does not start from the first pair's conclusions. Do not open other units' directories under research/network-risk/cycles unless your brief names a file there.

Standards for what you hand back:
- A candidate is a concrete claim: file and line in src/, the exact call sequence or input, the balances or values before and after, which of the four invariants of the brief it breaks, and a deterministic local witness (a forge test in your private tree, a halmos or z3 result, or exact arithmetic) with the command to rerun it. A suspicion with no witness goes under residual, not under candidates.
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
const results = await pipeline(
  A.lenses,
  (l) => agent(finderPrompt(l), { label: `hunt:${l.id}`, phase: 'Hunt', schema: FINDER_SCHEMA, model: l.model || undefined }),
  async (found, l) => {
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
)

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
    const re = f.residual.map((x) => `  residual: ${x}`).join('\n')
    return `Lens ${r.lens}: ${f.summary}\n${ca}\n${cl}\n${re}`
  })
  .join('\n\n')

const critic = await agent(
  `${COMMON}

You are the critic of cycle ${A.cycle}. You do not hunt; you judge coverage. Read the result files of this cycle (${ROOT}/${DIR}/*/RESULT.md) and of the earlier hunt work listed here: ${(A.prior || []).join(', ') || 'none'}. Then read src/ yourself (every file outside src/test) so your judgement rests on the code, not on the reports.

Digest of this cycle as the units reported it:

${digest}

Answer: (1) verdict in two sentences: was a path found and verified, and if not, what is the strongest statement the machine checks support; (2) uncovered: every surface of src/, and every pairing of a source behaviour with a confirmed network difference, that no unit has put under a machine check with a negative control, each with one sentence on why it matters for custody or liveness; (3) weakChecks: checks reported as clean whose negative control is missing, trivial, or does not match the claim; (4) nextLenses: at most four lenses for the next cycle, each with an id (kebab-case), a title and a brief precise enough to hand to an engineer who has not seen this review: what to build, on which files, which inputs, what counts as a counterexample. Prefer depth on one surface over breadth. A lens that asks whether a network executes standard opcodes correctly is rejected, and so is one about governance, operators, token issuers or third-party rebasing tokens. Write your answer also to ${ROOT}/${DIR}/critic.md.`,
  { label: 'critic', phase: 'Critic', schema: CRITIC_SCHEMA, model: A.criticModel || undefined }
)

return { cycle: A.cycle, lenses: done.map((r) => ({ lens: r.lens, summary: r.found ? r.found.summary : null, candidates: r.found ? r.found.candidates.length : 0, clean: r.found ? r.found.clean.length : 0, verdicts: r.verdicts.map((v) => ({ title: v.candidate.title, real: v.verdict ? v.verdict.real : null, reason: v.verdict ? v.verdict.reason : null })) })), confirmed, critic }
