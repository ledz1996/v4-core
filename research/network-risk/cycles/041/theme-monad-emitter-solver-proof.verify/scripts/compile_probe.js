const fs=require('fs');const [solc,src,out]=process.argv.slice(2);const s=require(solc)
const r=JSON.parse(s.compile(JSON.stringify({language:'Solidity',sources:{'Probe.sol':{content:fs.readFileSync(src,'utf8')}},settings:{optimizer:{enabled:true,runs:200},evmVersion:'cancun',outputSelection:{'*':{'*':['evm.deployedBytecode.object']}}}})))
if((r.errors||[]).some(e=>e.severity==='error')){console.error(JSON.stringify(r.errors));process.exit(1)}
fs.writeFileSync(out,r.contracts['Probe.sol'].Probe.evm.deployedBytecode.object);console.log('ok',s.version())
