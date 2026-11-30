"""Fetch the old VM tests (raw bytecode with expected storage, one JSON per test) from
ethereum/legacytests Constantinople/VMTests. raw.githubusercontent.com serves no listing and the repository
is too large for the jsDelivr listing, so the names below are candidates written from memory of that suite;
every 404 is recorded and counted. Writes out/fetch-legacy-vm.json."""
import os, json, hashlib, subprocess, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
BASE = 'https://raw.githubusercontent.com/ethereum/legacytests/master/Constantinople/VMTests/'
def rng(p, a, b, s=''): return [f'{p}{i}{s}' for i in range(a, b + 1)]
N = {
 'vmArithmeticTest': rng('add', 0, 4) + ['addmod0', 'addmod1', 'addmod1_overflow2', 'addmod1_overflow3', 'addmod1_overflow4', 'addmod1_overflowDiff', 'addmod2', 'addmod2_0', 'addmod2_1', 'addmod3', 'addmod3_0',
   'addmodBigIntCast', 'addmodDivByZero', 'addmodDivByZero1', 'addmodDivByZero2', 'addmodDivByZero3', 'arith1', 'div1', 'divBoostBug'] + rng('divByNonZero', 0, 3) + ['divByZero', 'divByZero_2'] + rng('exp', 0, 8)
   + [f'expPowerOf2_{k}' for k in (2, 4, 8, 16, 32, 64, 128, 256)] + rng('expPowerOf256_', 1, 33) + rng('expPowerOf256Of256_', 0, 33) + ['expXY', 'expXY_success', 'fibbonacci_unrolled'] + rng('mod', 0, 4) + ['modByZero']
   + rng('mul', 0, 7) + ['mulUnderFlow', 'mulmod0', 'mulmod1', 'mulmod1_overflow', 'mulmod1_overflow2', 'mulmod1_overflow3', 'mulmod1_overflow4', 'mulmod2', 'mulmod2_0', 'mulmod2_1', 'mulmod3', 'mulmod3_0', 'mulmod4',
   'mulmoddivByZero', 'mulmoddivByZero1', 'mulmoddivByZero2', 'mulmoddivByZero3', 'not1'] + rng('sdiv', 0, 9) + rng('sdivByZero', 0, 2) + ['sdiv_dejavu', 'sdiv_i256min', 'sdiv_i256min2', 'sdiv_i256min3',
   'signextendInvalidByteNumber', 'signextend_00', 'signextend_0_BigByte', 'signextend_AlmostBiggestByte', 'signextend_BigByteBigByte', 'signextend_BigBytePlus1_2', 'signextend_BigByte_0', 'signextend_BitIsNotSet',
   'signextend_BitIsNotSetInHigherByte', 'signextend_BitIsSetInHigherByte', 'signextend_Overflow_dj42', 'signextend_bigBytePlus1', 'signextend_bitIsSet'] + rng('smod', 0, 7) + ['smod8_byZero', 'smod_i256min1', 'smod_i256min2', 'stop'] + rng('sub', 0, 4),
 'vmBitwiseLogicOperation': rng('and', 0, 5) + rng('byte', 0, 11) + ['byteBN'] + rng('eq', 0, 2) + rng('gt', 0, 3) + rng('iszero', 0, 2) + ['iszeo2'] + rng('lt', 0, 3) + rng('not', 0, 5) + rng('or', 0, 5) + rng('sgt', 0, 4) + rng('slt', 0, 4) + rng('xor', 0, 5),
 'vmIOandFlowOperations': ['DynamicJump0_AfterJumpdest', 'DynamicJump0_AfterJumpdest3', 'DynamicJump0_foreverOutOfGas', 'DynamicJump0_jumpdest0', 'DynamicJump0_jumpdest2', 'DynamicJump0_withoutJumpdest', 'DynamicJump1',
   'DynamicJumpAfterStop', 'DynamicJumpInsidePushWithJumpDest', 'DynamicJumpInsidePushWithoutJumpDest', 'DynamicJumpJD_DependsOnJumps0', 'DynamicJumpJD_DependsOnJumps1'] + rng('DynamicJumpPathologicalTest', 0, 3)
   + ['DynamicJumpStartWithJumpDest', 'DynamicJump_value1', 'DynamicJump_value2', 'DynamicJump_value3', 'DynamicJump_valueUnderflow', 'DynamicJumpi0', 'DynamicJumpi1', 'DynamicJumpi1_jumpdest', 'DynamicJumpiAfterStop',
   'DynamicJumpiOutsideBoundary', 'DynamicJumpifInsidePushWithJumpDest', 'DynamicJumpifInsidePushWithoutJumpDest', 'JDfromStorageDynamicJump0_AfterJumpdest', 'JDfromStorageDynamicJump0_AfterJumpdest3',
   'JDfromStorageDynamicJump0_foreverOutOfGas', 'JDfromStorageDynamicJump0_jumpdest0', 'JDfromStorageDynamicJump0_jumpdest2', 'JDfromStorageDynamicJump0_withoutJumpdest', 'JDfromStorageDynamicJump1',
   'JDfromStorageDynamicJumpInsidePushWithJumpDest', 'JDfromStorageDynamicJumpInsidePushWithoutJumpDest', 'JDfromStorageDynamicJumpi0', 'JDfromStorageDynamicJumpi1', 'JDfromStorageDynamicJumpi1_jumpdest',
   'JDfromStorageDynamicJumpiAfterStop', 'JDfromStorageDynamicJumpiOutsideBoundary', 'JDfromStorageDynamicJumpifInsidePushWithJumpDest', 'JDfromStorageDynamicJumpifInsidePushWithoutJumpDest',
   'bad_indirect_jump1', 'bad_indirect_jump2', 'byte1', 'calldatacopyMemExp', 'codecopyMemExp', 'deadCode_1', 'dupAt51becameMload', 'for_loop1', 'for_loop2', 'gas0', 'gas1', 'gasOverFlow'] + rng('indirect_jump', 1, 4)
   + ['jump0_AfterJumpdest', 'jump0_AfterJumpdest3', 'jump0_foreverOutOfGas', 'jump0_jumpdest0', 'jump0_jumpdest2', 'jump0_outOfBoundary', 'jump0_withoutJumpdest', 'jump1', 'jumpAfterStop', 'jumpDynamicJumpSameDest', 'jumpHigh',
   'jumpInsidePushWithJumpDest', 'jumpInsidePushWithoutJumpDest', 'jumpOntoJump', 'jumpTo1InstructionafterJump', 'jumpTo1InstructionafterJump_jumpdestFirstInstruction', 'jumpTo1InstructionafterJump_noJumpDest',
   'jumpToUint64maxPlus1', 'jumpToUintmaxPlus1', 'jumpdestBigList', 'jumpi0', 'jumpi1', 'jumpi1_jumpdest', 'jumpiAfterStop', 'jumpiOutsideBoundary', 'jumpiToUint64maxPlus1', 'jumpiToUintmaxPlus1', 'jumpi_at_the_end',
   'jumpifInsidePushWithJumpDest', 'jumpifInsidePushWithoutJumpDest', 'kv1', 'log1MemExp', 'loop_stacklimit_1020', 'loop_stacklimit_1021', 'memory1', 'mloadError0', 'mloadError1', 'mloadMemExp', 'mloadOutOfGasError2']
   + rng('msize', 0, 3) + ['mstore0', 'mstore1', 'mstore8MemExp', 'mstore8WordToBigError', 'mstore8_0', 'mstore8_1', 'mstoreMemExp', 'mstoreWordToBigError', 'mstore_mload0', 'pc0', 'pc1', 'pop0', 'pop1', 'return1', 'return2',
   'sha3MemExp', 'sstore_load_0', 'sstore_load_1', 'sstore_load_2', 'sstore_underflow', 'stack_loop', 'stackjump1', 'swapAt52becameMstore', 'when'],
 'vmPushDupSwapTest': rng('dup', 1, 16) + ['dup2error'] + rng('push', 1, 33) + ['push1_missingStack', 'push32AndSuicide', 'push32FillUpInputWithZerosAtTheEnd', 'push32Undefined', 'push32Undefined2', 'push32Undefined3'] + rng('swap', 1, 16) + ['swap2error', 'swapjump1'],
 'vmSha3Test': rng('sha3_', 0, 6) + ['sha3_bigOffset', 'sha3_bigOffset2', 'sha3_bigSize'] + [f'sha3_memSizeNoQuadraticCost{k}' for k in ('31', '32', '32_zeroSize', '33', '63', '64', '64_2', '65')]
   + [f'sha3_memSizeQuadraticCost{k}' for k in ('32', '32_zeroSize', '33', '63', '64', '64_2', '65')],
}
def get(dn):
    d, n = dn; dest = os.path.join(W, 'dl/legacytests/vm', d, n + '.json'); os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not (os.path.exists(dest) and os.path.getsize(dest)):
        r = subprocess.run(['curl', '-s', '-o', dest + '.part', '-w', '%{http_code}', '--max-time', '40', '--retry', '2', BASE + f'{d}/{n}.json'], capture_output=True, text=True)
        code = int(r.stdout.strip() or 0)
        if code == 200: os.replace(dest + '.part', dest)
        else:
            if os.path.exists(dest + '.part'): os.remove(dest + '.part')
            return {'dir': d, 'name': n, 'http': code, 'url': BASE + f'{d}/{n}.json'}
    return {'dir': d, 'name': n, 'http': 200, 'url': BASE + f'{d}/{n}.json', 'path': os.path.relpath(dest, W), 'sha256': hashlib.sha256(open(dest, 'rb').read()).hexdigest()}
jobs = [(d, n) for d, ns in N.items() for n in ns]
with cf.ThreadPoolExecutor(12) as ex: res = list(ex.map(get, jobs))
json.dump(res, open(os.path.join(W, 'out/fetch-legacy-vm.json'), 'w'), indent=0)
import collections
print(collections.Counter((r['dir'], r['http']) for r in res)); print([r['name'] for r in res if r['http'] != 200])
