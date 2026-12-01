import re,os,json,sys
R='/home/user/v4-core/research/network-risk/cycles/047/engine-map/src'
pats={
 'go':{'MUL':r'func opMul\b','DIV':r'func opDiv\b','SDIV':r'func opSdiv\b','MOD':r'func opMod\b','SMOD':r'func opSmod\b','ADDMOD':r'func opAddmod\b','MULMOD':r'func opMulmod\b','EXP':r'func opExp\b','SIGNEXTEND':r'func opSignExtend\b','BYTE':r'func opByte\b','SHL':r'func opSHL\b','SHR':r'func opSHR\b','SAR':r'func opSAR\b','MCOPY':r'func opMcopy\b','KECCAK256':r'func opKeccak256\b','RETURNDATACOPY':r'func opReturnDataCopy\b','CALL':r'func opCall\b','TLOAD':r'func opTload\b','TSTORE':r'func opTstore\b','callGas(63/64)':r'func callGas\b','memoryCopier/MCOPY gas':r'func gasMcopy\b|func memoryMcopy\b','evm.Call(snapshot/revert)':r'func \(evm \*EVM\) Call\(','journal revert':r'func \(j \*journal\) revert\(|func \(s \*StateDB\) RevertToSnapshot','transient storage map':r'type transientStorage|func \(t transientStorage\)|func newTransientStorage','Prepare resets transient':r'transientStorage = newTransientStorage\(\)|func \(s \*StateDB\) Prepare\(','bor state-sync Prepare':r'func PrepareStateSyncContext|state.Prepare\(|st.state.Prepare\('},
 'uint256':{'Mul':r'func \(z \*Int\) Mul\(','Div':r'func \(z \*Int\) Div\(','SDiv':r'func \(z \*Int\) SDiv\(','Mod':r'func \(z \*Int\) Mod\(','SMod':r'func \(z \*Int\) SMod\(','AddMod':r'func \(z \*Int\) AddMod\(','MulMod':r'func \(z \*Int\) MulMod\(','Exp':r'func \(z \*Int\) Exp\(','ExtendSign':r'func \(z \*Int\) ExtendSign\(','Byte':r'func \(z \*Int\) Byte\(','Lsh':r'func \(z \*Int\) Lsh\(','Rsh':r'func \(z \*Int\) Rsh\(','SRsh':r'func \(z \*Int\) SRsh\(','udivrem':r'func udivrem\(','reduce4':r'func reduce4\(','umul':r'func umul\(','umulHop':r'func umulHop\(','umulStep':r'func umulStep\(','Reciprocal':r'func Reciprocal\(','reduce4(method)':r'func \(z \*Int\) reduce4\(|func reduce4\(','MulModWithReciprocal':r'func \(z \*Int\) MulModWithReciprocal\('},
 'rust_revm':{'mul/div/rem/sdiv/smod/addmod/mulmod/exp/signextend':r'pub fn (mul|div|sdiv|rem|smod|addmod|mulmod|exp|signextend)\b','shl/shr/sar/byte':r'pub fn (shl|shr|sar|byte)\b','mcopy':r'pub fn mcopy\b','keccak256':r'pub fn keccak256\b','returndatacopy':r'pub fn returndatacopy\b','call*':r'pub fn (call|callcode|delegatecall|staticcall)\b','tload/tstore':r'pub fn (tload|tstore)\b','journal checkpoint/revert':r'pub fn (checkpoint|checkpoint_revert|checkpoint_commit|commit_tx|discard_tx|finalize|tload|tstore)\b','call gas 63/64':r'63/64|gas_limit_stipend|call_stipend|fn calc_call_gas|fn call_gas','i256':r'pub fn i256_(div|mod)|fn i256_','mega 98/100 forward_gas_ext':r'pub mod forward_gas_ext|FRAME_LIMIT_NUMERATOR|fn max_forward_limit','tempo AA execute_batch (one checkpoint, no transient clear between calls)':r'^fn execute_batch|host.state\(\).checkpoint\(\)|host.state_mut\(\).rollback\(checkpoint','reth/tempo JIT switch':r'default_value_t = false|jit = \[|if !jit.enabled|fn build_evm_config','arc opcode override / subcall checkpoint':r'insert_instruction\(|fn insert_arc_selfdestruct_instruction|journal_mut\(\).checkpoint\(\)','bor state-sync Prepare':r'func PrepareStateSyncContext|state.Prepare\(|st.state.Prepare\('},
 'ruint':{'mul':r'fn (wrapping_mul|overflowing_mul|checked_mul|mul_mod|mul_redc)\b','div':r'fn (div_rem|wrapping_div|wrapping_rem|checked_div|checked_rem|div_ceil)\b','algorithms div':r'fn (div|div_nx1|div_2x1|div_3x2|reciprocal\w*|div_nxm\w*|div_rem\w*)\b','add_mod':r'fn add_mod\b','pow':r'fn (pow|wrapping_pow|checked_pow|overflowing_pow)\b','shifts':r'fn (wrapping_shl|wrapping_shr|arithmetic_shr|overflowing_shl|overflowing_shr|checked_shl|checked_shr)\b'},
 'cpp':{'eth_call InterpreterOnly / blocks Dual':r'vm::VM::InterpreterOnly|vm::VM::Dual','per-tx State / merge':r'State state\{block_state_|block_state_.merge|void push\(\)|void pop_accept\(\)|void pop_reject\(\)','mulmod/addmod/exp/signextend/sdiv/smod/div/mod':r'\b(mulmod|addmod|exp|signextend|sdivrem|smod|sdiv|udivrem|mul|mod)\b *\(','call gas /64':r'/ 64','transient':r'(get|set)_transient_storage|tload|tstore','returndatacopy':r'returndatacopy','mcopy':r'mcopy','keccak':r'keccak256','sar/shl/shr/byte':r'\b(sar|shl|shr|byte)\b *\('},
}
def kind(p):
    if p.endswith('.go'): return 'uint256' if 'uint256-' in p else 'go'
    if p.endswith('.toml'): return 'rust_revm'
    if p.endswith('.rs'): return 'ruint' if '/ruint-' in p or p.split('/')[0].startswith('ruint') else 'rust_revm'
    return 'cpp'
out={}
for d in sorted(os.listdir(R)):
    ent={}
    for root,_,fs in os.walk(os.path.join(R,d)):
        for f in fs:
            p=os.path.join(root,f)
            if not re.search(r'\.(go|rs|hpp|cpp|S|toml)$',f): continue
            k=kind(p if 'ruint' not in d else p+'/ruint-')
            if d.startswith('ruint'): k='ruint'
            if d.startswith('intx') or d.startswith('monad'): k='cpp'
            rel=os.path.relpath(p,os.path.join(R,d))
            try: lines=open(p,errors='replace').read().split('\n')
            except: continue
            for name,pat in pats[k].items():
                for i,l in enumerate(lines,1):
                    if re.search(pat,l) and not l.lstrip().startswith(('//','///')):
                        ent.setdefault(name,[]).append(f'{rel}:{i}')
    out[d]={k:v[:12] for k,v in ent.items()}
json.dump(out,open('/home/user/v4-core/research/network-risk/cycles/047/engine-map/results/handler_index.json','w'),indent=1)
for d,e in out.items(): print(d,len(e),sum(len(v) for v in e.values()))
