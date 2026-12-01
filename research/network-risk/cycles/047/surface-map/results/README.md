# SrcProbe: selectors, examples, expected values

Probe runtime: `results/SrcProbe.runtime.hex` (13544 bytes). ABI: `results/SrcProbe.abi.json`. Source: `harness/SrcProbe.sol` (imports `src/libraries/*`, `src/types/*` unchanged).
Build: default profile (solc 0.8.26, via_ir, optimizer_runs 44444444, cancun), `forge build` in `tree/` with the probe copied to `tree/test/SrcProbe.sol`.

## How to use against any network (read-only)

The probe has no constructor and no immutables. Place the runtime at any scratch address with a state override on `eth_call`:

```
curl -s -X POST -H "content-type: application/json" --data @results/curl/probe_mulDiv.json $RPC
```

Body shape (`results/curl/probe_mulDiv.json` is exactly this with the full hex in `code`):

```json
{"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":"0x00000000000000000000000000000000b0b0cafe","data":"0xaa9a0912<a><b><d>"},"latest",{"0x00000000000000000000000000000000b0b0cafe":{"code":"0x<SrcProbe.runtime.hex>"}}]}
```

Generate other bodies with `python3 -I harness/probe.py`-based helpers: `Probe(rpc, addr, code).body(sig, args)` (see `harness/mkbody.py`). Batches of more than about 30 calls with the 27 KB override exceed anvil default 2 MB body limit; other nodes may differ.

Expected return of the body in `results/curl/probe_mulDiv.json` (mulDiv(2^96, 3*2^96, 2^100)): `0x0000000000000000000000000000000000000000300000000000000000000000`.
Return values are ABI words; a revert returns the 4-byte custom error selector (e.g. `0x0d89438e` DelegateCallNotAllowed, `0x93dafdf1` SafeCastOverflow, `0x8b86327a` InvalidTick(int24), `0x61487524` InvalidSqrtPrice(uint160), `0xd4d8f3e6` TickMisaligned) or empty data for bare `require`.

## Selector table (one example each; expected computed in python3 from `harness/probe.py` reference model)

| selector | signature | example args | expected | live anvil eth_call |
|---|---|---|---|---|
| 0x184be664 | `absDiff(uint160,uint160)` | `[5, 12]` | `7` | agrees |
| 0x402d44fb | `addDelta(uint128,int128)` | `[1000, -1]` | `999` | agrees |
| 0xf27a411e | `balanceDeltaAdd(int256,int256)` | `[-1701411834604692317316873037158841057273, 680564733841876926926749214863536422915]` | `-1020847100762815390390123822295304634358` | agrees |
| 0xe57b7a58 | `balanceDeltaAmount0(int256)` | `[-1701411834604692317316873037158841057273]` | `-5` | agrees |
| 0x4d1f4cdd | `balanceDeltaAmount1(int256)` | `[-1701411834604692317316873037158841057273]` | `7` | agrees |
| 0x72c8b85f | `balanceDeltaSub(int256,int256)` | `[-1701411834604692317316873037158841057273, 680564733841876926926749214863536422915]` | `-2381976568446569244243622252022377480188` | agrees |
| 0xfca6ae6f | `beforeSwapSpecified(int256)` | `[-1701411834604692317316873037158841057273]` | `-5` | agrees |
| 0x323f6d47 | `beforeSwapUnspecified(int256)` | `[-1701411834604692317316873037158841057273]` | `7` | agrees |
| 0x7ececbd1 | `calculatePositionKey(address,int24,int24,bytes32)` | `[97433442488726861213578988847752201310395502865, -60, 60, 7]` | `0x2e3a51f5926c16cfe6fbf3d47ebd10b1e3354fbf2cb1b3b4a81b4f826880ea61` | agrees |
| 0x7d3d5969 | `calculateSwapFee(uint16,uint24)` | `[1000, 3000]` | `3997` | agrees |
| 0xa942d18e | `compress(int24,int24)` | `[-61, 60]` | `-2` | agrees |
| 0xf60cb809 | `computeDeltaSlot(address,address)` | `[97433442488726861213578988847752201310395502865, 0]` | `0xf043c50fe795c69f30b8ff78b84032dc53a9d87ca283ae10a1dacfbb648e83ef` | agrees |
| 0x100d3f74 | `computeSwapStep(uint160,uint160,uint128,int256,uint24)` | `[79228162514264337593543950336, 76886731765546235930195592749, 1000000000000000000, -1000000000000000, 3000]` | `79149250711305166342700278159, 997000000000000, 996006981039903, 3000000000000` | agrees |
| 0x09d21d96 | `currencyFromId(uint256)` | `[1606938044258990275541962092341162602522202993782792835314483]` | `13107` | agrees |
| 0xb6116b3a | `currencyToId(address)` | `[194866884977453722427157977695504402620791005730]` | `194866884977453722427157977695504402620791005730` | agrees |
| 0x40226b32 | `divRoundingUp(uint256,uint256)` | `[7, 2]` | `4` | agrees |
| 0x2c32d4b6 | `getAmount0Delta(uint160,uint160,uint128,bool)` | `[76886731765546235930195592749, 81640896826356156310682304525, 1000000000000000000, True]` | `60005999255049927` | agrees |
| 0x5975f645 | `getAmount0DeltaSigned(uint160,uint160,int128)` | `[76886731765546235930195592749, 81640896826356156310682304525, 1000000000000000000]` | `-60005999255049927` | agrees |
| 0x48a0c5bd | `getAmount1Delta(uint160,uint160,uint128,bool)` | `[76886731765546235930195592749, 81640896826356156310682304525, 1000000000000000000, False]` | `60005999255049926` | agrees |
| 0x676b7313 | `getAmount1DeltaSigned(uint160,uint160,int128)` | `[76886731765546235930195592749, 81640896826356156310682304525, -1000000000000000000]` | `60005999255049926` | agrees |
| 0xb98e285f | `getInitialLPFee(uint24)` | `[8388608]` | `0` | agrees |
| 0x157f652f | `getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)` | `[79228162514264337593543950336, 1000000000000000000, 1000000000000000, True]` | `79149013500763574019524425911` | agrees |
| 0xfb4de288 | `getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)` | `[79228162514264337593543950336, 1000000000000000000, 1000000000000000, True]` | `79307390676778601931137494286` | agrees |
| 0xaa58276a | `getNextSqrtPriceFromInput(uint160,uint128,uint256,bool)` | `[79228162514264337593543950336, 1000000000000000000, 1000000000000000, True]` | `79149013500763574019524425911` | agrees |
| 0xfedf2b5f | `getNextSqrtPriceFromOutput(uint160,uint128,uint256,bool)` | `[79228162514264337593543950336, 1000000000000000000, 1000000000000000, False]` | `79307469984248586179723674011` | agrees |
| 0x511f832e | `getOneForZeroFee(uint24)` | `[1228900]` | `300` | agrees |
| 0x8147b13b | `getSqrtPriceAtTick(int24)` | `[-887272]` | `4295128739` | agrees |
| 0xad1e5e23 | `getSqrtPriceTarget(bool,uint160,uint160)` | `[True, 78990846045029531151608375685, 78833030112140176575862854578]` | `78990846045029531151608375685` | agrees |
| 0x1b8986d3 | `getTickAtSqrtPrice(uint160)` | `[146870458338965608271414022015]` | `12345` | agrees |
| 0xb3dbcf8b | `getZeroForOneFee(uint24)` | `[1228900]` | `100` | agrees |
| 0xf6c36467 | `hasPermission(address,uint160)` | `[192, 128]` | `True` | agrees |
| 0xe3d66829 | `isDynamicFee(uint24)` | `[8388608]` | `True` | agrees |
| 0x31027b73 | `isOverride(uint24)` | `[4197304]` | `True` | agrees |
| 0x802d8a15 | `isValidHookAddress(address,uint24)` | `[192, 3000]` | `True` | agrees |
| 0xc2aee212 | `isValidLPFee(uint24)` | `[1000001]` | `False` | agrees |
| 0x30346649 | `isValidProtocolFee(uint24)` | `[4097000]` | `True` | agrees |
| 0xd230d23f | `leastSignificantBit(uint256)` | `[453347182355485940514816]` | `77` | agrees |
| 0xef675edd | `maxUsableTick(int24)` | `[60]` | `887220` | agrees |
| 0x9ecaed48 | `minUsableTick(int24)` | `[60]` | `-887220` | agrees |
| 0xe6bcbc65 | `mostSignificantBit(uint256)` | `[1606938044258990275541962092341162602522202993782792835301376]` | `200` | agrees |
| 0xaa9a0912 | `mulDiv(uint256,uint256,uint256)` | `[79228162514264337593543950336, 237684487542793012780631851008, 1267650600228229401496703205376]` | `14855280471424563298789490688` | agrees |
| 0x0af8b27f | `mulDivRoundingUp(uint256,uint256,uint256)` | `[10, 10, 3]` | `34` | agrees |
| 0x3e7b7779 | `position(int24)` | `[-1]` | `-1, 255` | agrees |
| 0xc801c4ce | `removeOverrideFlag(uint24)` | `[4197304]` | `3000` | agrees |
| 0x231d0711 | `removeOverrideFlagAndValidate(uint24)` | `[4197304]` | `3000` | agrees |
| 0xb1932f84 | `simpleMulDiv(uint256,uint256,uint256)` | `[7, 5, 3]` | `11` | agrees |
| 0xc90235da | `slot0LpFee(bytes32)` | `[1234128418187063873156962420933706206070429674265666663388549218304]` | `3000` | agrees |
| 0x1e9241ef | `slot0ProtocolFee(bytes32)` | `[1234128418187063873156962420933706206070429674265666663388549218304]` | `7` | agrees |
| 0x19b81c5c | `slot0SetLpFee(bytes32,uint24)` | `[0, 3000]` | `0x000000000bb80000000000000000000000000000000000000000000000000000` | agrees |
| 0x1afacedc | `slot0SetProtocolFee(bytes32,uint24)` | `[0, 7]` | `0x0000000000000000070000000000000000000000000000000000000000000000` | agrees |
| 0xd07eb727 | `slot0SetSqrtPriceX96(bytes32,uint160)` | `[0, 79228162514264337593543950336]` | `0x0000000000000000000000000000000000000001000000000000000000000000` | agrees |
| 0x700ca1cf | `slot0SetTick(bytes32,int24)` | `[0, -60]` | `0x000000000000000000ffffc40000000000000000000000000000000000000000` | agrees |
| 0xc3e4e7da | `slot0SqrtPriceX96(bytes32)` | `[1234128418187063873156962420933706206070429674265666663388549218304]` | `79228162514264337593543950336` | agrees |
| 0x2d8055c0 | `slot0Tick(bytes32)` | `[1234128418187063873156962420933706206070429674265666663388549218304]` | `-60` | agrees |
| 0x82c66f87 | `tickSpacingToMaxLiquidityPerTick(int24)` | `[60]` | `11505354575363080317263139282924270` | agrees |
| 0x3be02e8a | `toBalanceDeltaRaw(int128,int128)` | `[-5, 7]` | `-1701411834604692317316873037158841057273` | agrees |
| 0xc56dfd50 | `toBeforeSwapDeltaRaw(int128,int128)` | `[-5, 7]` | `-1701411834604692317316873037158841057273` | agrees |
| 0x82881f29 | `toInt128FromInt256(int256)` | `[-5]` | `-5` | agrees |
| 0xfba43225 | `toInt128FromUint256(uint256)` | `[170141183460469231731687303715884105727]` | `170141183460469231731687303715884105727` | agrees |
| 0xdfbe873b | `toInt256(uint256)` | `[5]` | `5` | agrees |
| 0xd9c7fde5 | `toUint128FromInt128(int128)` | `[5]` | `5` | agrees |
| 0x61c703d3 | `toUint128FromUint256(uint256)` | `[170141183460469231731687303715884105728]` | `170141183460469231731687303715884105728` | agrees |
| 0xdfef6beb | `toUint160(uint256)` | `[730750818665451459101842416358141509827966271488]` | `730750818665451459101842416358141509827966271488` | agrees |
| 0x0506073c | `validateLPFee(uint24)` | `[1000000]` | `` | agrees |
| 0x7e0d4735 | `flipThenNext(int24[],int24,int24,bool)  [lte=True]` | `[[0, 60, 120], 60, 61, True]` | `60, True, 7, 0` | agrees |
| 0x7e0d4735 | `flipThenNext(int24[],int24,int24,bool)  [lte=False]` | `[[0, 60, 120], 60, 61, False]` | `120, True, 7, 0` | agrees |
| 0x1a6fcbe5 | `parseSelector(bytes)` | `[b'\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f \x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x0b\xb8']` | `0x0102030400000000000000000000000000000000000000000000000000000000` | agrees |
| 0x6797b031 | `parseFee(bytes)` | `[b'\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f \x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x0b\xb8']` | `3000` | agrees |
| 0x0c761f50 | `parseReturnDelta(bytes)` | `[b'\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f \x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x05\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x0b\xb8']` | `5` | agrees |
| 0xe5208ad5 | `transientSlots()` | `[]` | `0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23, 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b, 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95, 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9` | agrees |
| 0x3b79ea23 | `flipTick(int24,int24)` | `(storage-backed; stateless eth_call sees an empty bitmap: use flipThenNext)` | `next=(compressed-bitPos)*spacing, initialized=false on empty bitmap; bitmapWord=0` | not exercised statelessly |
| 0xef2cdce4 | `nextInitializedTickWithinOneWord(int24,int24,bool)` | `(storage-backed; stateless eth_call sees an empty bitmap: use flipThenNext)` | `next=(compressed-bitPos)*spacing, initialized=false on empty bitmap; bitmapWord=0` | not exercised statelessly |
| 0xaf0d50cc | `bitmapWord(int16)` | `(storage-backed; stateless eth_call sees an empty bitmap: use flipThenNext)` | `next=(compressed-bitPos)*spacing, initialized=false on empty bitmap; bitmapWord=0` | not exercised statelessly |

Missing rows: none
Rows with DIFF: 0

## Observed implementation facts (EVM semantics visible through the probe)

* `getNextSqrtPriceFromAmount1RoundingDown(sqrtP, 0, amount<=2^160-1, add=false)` returns `sqrtP` unchanged instead of reverting (UnsafeMath.divRoundingUp divides by zero in assembly, EVM returns 0). Callers guard liquidity != 0 in `getNextSqrtPriceFromInput/Output`; see sensitivity.json site S-SPM-07.
* `TickBitmap.compress(tick, 0)` returns 0 (sdiv/smod by zero in EVM give 0); PoolManager.initialize bounds tickSpacing to [1, 32767].

## PoolManager (this checkout) at a scratch address

* File: `results/PoolManager.runtime.0x5FbDB2315678afecb367f032d93F642f64180aa3.hex` (24009 bytes, 1 immutable: the 20-byte `address(this)` embedded by NoDelegateCall at byte offset 13618..13637 of the runtime, right after a PUSH20 at 13617).
* Produced by: fresh `anvil --hardfork cancun`, `cast send --unlocked --from 0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266 --create <creationBytecode ++ abi.encode(owner)>` (deployer nonce 0), owner = `0x00000000000000000000000000000000000c0de0`, then `cast code`.
* `owner` is storage slot 0 (low 160 bits), see `results/PoolManager.storageLayout.json`; slot 1 protocolFeesAccrued, 2 protocolFeeController, 3 isOperator, 4 balanceOf, 5 allowance, 6 _pools.
* Override body at the scratch address (owner set through `stateDiff` slot 0): `results/curl/poolmanager_initialize_at_scratch.json` returns tick `0x00..00` (success). The same code at another address (`results/curl/poolmanager_initialize_at_other_address.json`) reverts `0x0d89438e` (DelegateCallNotAllowed), which proves the immutable must match the address used in the override.
* Runtime in `results/ir/PoolManager.deployedBytecode.hex` differs from the deployed runtime only in the 20 immutable bytes (zeros at compile time).
