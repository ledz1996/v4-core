// Route 1 for the named-pool canaries: exact integers from src/ formulas. Input: out/reach-<chain>.json (pool state and node answers).
const fs = require('fs');
const Q96 = 1n << 96n, Q128 = 1n << 128n;
const cd = (a, b) => (a + b - 1n) / b;
const a0 = (pa, pb, L, up) => { if (pa > pb) [pa, pb] = [pb, pa]; const n1 = L << 96n, n2 = pb - pa; return up ? cd(cd(n1 * n2, pb), pa) : ((n1 * n2) / pb) / pa; };
const out = [];
for (const cid of [4326, 999]) {
  // integers of 16 digits or more are quoted before parsing so that no precision is lost
  const j = JSON.parse(fs.readFileSync(`out/reach-${cid}.json`, 'utf8').replace(/([:\[,]\s*)(-?\d{16,})(?=\s*[,\]}])/g, '$1"$2"'));
  for (const c of j.cases) {
    const ans = c.answers[c.endpointsAnswered[0]];
    if (c.kind === 'donate') {
      const w = ans.words.map(x => BigInt('0x' + (x || '0')));
      const L = w[2], inc = Q128 / L;
      out.push({ chainId: cid, case: c.name, pool: c.pool, liquidity: L.toString(), route1_increment: inc.toString(), node_fg0_delta: (w[4] - w[0]).toString(), node_fg1_delta: (w[5] - w[1]).toString(),
        equal: (w[4] - w[0]) === inc && (w[5] - w[1]) === inc, endpointsAgree: c.endpointsAgree, endpoints: c.endpointsAnswered });
    }
    if (c.kind === 'exout' && c.zfo) {
      const P = BigInt(c.priceBefore), L = BigInt(c.liquidityBefore), f = BigInt(c.lpFee);
      const next = P - cd(1000n << 96n, L);                 // SqrtPriceMath.sol:103-119
      const ain = a0(next, P, L, true);                      // SwapMath.sol:100-101
      const fee = cd(ain * f, 1000000n - f);                 // SwapMath.sol:103
      out.push({ chainId: cid, case: c.name, pool: c.pool, priceBefore: P.toString(), liquidity: L.toString(), fee: Number(f), route1: { amount0: (-(ain + fee)).toString(), amount1: '1000', sqrtPriceX96: next.toString() },
        node: { amount0: String(c.swapDelta[0]), amount1: String(c.swapDelta[1]), sqrtPriceX96: String(c.priceAfter) },
        equal: String(c.swapDelta[0]) === (-(ain + fee)).toString() && String(c.swapDelta[1]) === '1000' && String(c.priceAfter) === next.toString() && String(c.liquidityAfter) === String(c.liquidityBefore), endpointsAgree: c.endpointsAgree });
    }
  }
}
fs.writeFileSync('out/canary-named.json', JSON.stringify(out, null, 1));
for (const o of out) console.log(o.chainId, o.case, 'equal', o.equal, o.route1_increment || JSON.stringify(o.route1));
