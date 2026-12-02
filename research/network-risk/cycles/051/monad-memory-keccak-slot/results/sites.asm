Warning: Transient storage as defined by EIP-1153 can break the composability of smart contracts: Since transient storage is cleared only at the end of the transaction and not at the end of the outermost call frame to the contract within a transaction, your contract may unintentionally misbehave when invoked multiple times in a complex transaction. To avoid this, be sure to clear all transient storage at the end of any call to your contract. The use of transient storage for reentrancy guards that are cleared at the end of the call is safe.
  --> src/libraries/CurrencyDelta.sol:39:13:
   |
39 |             tstore(hashSlot, next)
   |             ^^^^^^


======= research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol:Sites =======
EVM assembly:
    /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x80
      dup1
      0x40
      mstore
      jumpi(tag_3, iszero(lt(calldatasize, 0x04)))
      0x00
      dup1
      revert
    tag_3:
      shr(0xe0, calldataload(0x00))
      swap1
      dup2
      0x7eb39ea1
      eq
      tag_5
      jumpi
      pop
      dup1
      0xb3d76188
      eq
      tag_7
      jumpi
      0xc7e61dbe
      eq
      tag_9
      jumpi
      0x00
      dup1
      revert
    tag_9:
      jumpi(tag_17, callvalue)
      jumpi(tag_17, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x60))
      tag_15
      tag_1
      jump	// in
    tag_15:
      tag_16
      tag_2
      jump	// in
    tag_16:
      calldataload(0x44)
      swap2
      dup3
      0x0f
      signextend
      dup1
      swap4
      sub
      tag_17
      jumpi
        /* "src/libraries/CurrencyDelta.sol":547:785  assembly ("memory-safe") {... */
      0xffffffffffffffffffffffffffffffffffffffff
      dup1
      swap3
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/CurrencyDelta.sol":547:785  assembly ("memory-safe") {... */
      mstore
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x20
        /* "src/libraries/CurrencyDelta.sol":547:785  assembly ("memory-safe") {... */
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
      0x00
        /* "src/libraries/CurrencyDelta.sol":547:785  assembly ("memory-safe") {... */
      keccak256
        /* "src/libraries/CurrencyDelta.sol":1408:1484  assembly ("memory-safe") {... */
      swap1
      dup2
      tload
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      swap1
      dup1
      dup3
      add
      swap1
      dup2
      slt
      0x00
      dup4
      slt
      swap1
      dup1
      iszero
      dup3
      and
      swap2
      iszero
      and
      or
      tag_19
      jumpi
        /* "src/libraries/CurrencyDelta.sol":1526:1597  assembly ("memory-safe") {... */
      dup1
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/CurrencyDelta.sol":1526:1597  assembly ("memory-safe") {... */
      swap4
      tstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      dup3
      mload
      swap2
      dup3
      mstore
      0x20
      dup3
      add
      mstore
      return
    tag_19:
      mstore(0x00, 0x4e487b7100000000000000000000000000000000000000000000000000000000)
      mstore(0x04, 0x11)
      revert(0x00, 0x24)
    tag_17:
      0x00
      dup1
      revert
    tag_7:
      jumpi(tag_17, callvalue)
      jumpi(tag_17, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x60))
      tag_25
      tag_1
      jump	// in
    tag_25:
      tag_26
      tag_2
      jump	// in
    tag_26:
      swap1
      calldataload(0x44)
      swap1
      0xffffffffffffffffffffffffffffffffffffffff
      dup2
      and
      swap1
        /* "src/types/Currency.sol":4998:5056  Currency.unwrap(currency) == Currency.unwrap(ADDRESS_ZERO) */
      dup2
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      tag_27
      jumpi
        /* "src/types/Currency.sol":1809:1972  assembly ("memory-safe") {... */
      pop
      pop
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/types/Currency.sol":1809:1972  assembly ("memory-safe") {... */
      dup1
      dup1
      dup1
      swap4
      dup6
      gas
      call
        /* "src/types/Currency.sol":2085:2093  !success */
      iszero
        /* "src/types/Currency.sol":2081:2208  if (!success) {... */
      tag_29
      jumpi
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      stop
        /* "src/types/Currency.sol":2081:2208  if (!success) {... */
    tag_29:
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      and(add(returndatasize, 0x1f), 0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0)
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffffffffffffffffffffffffffffffffffffff
      0x40
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      mload
      swap3
        /* "src/libraries/CustomRevert.sol":3710:3731  WrappedError.selector */
      0x90bfb86500000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup5
      mstore
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
      0x24
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
      0x80
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x44
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
      dup1
      0xa0
      add
      0x64
      dup4
      add
      mstore
      returndatasize
      0x84
      dup4
      add
      mstore
      returndatasize
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup5
      add
      returndatacopy
        /* "src/types/Currency.sol":2163:2192  NativeTransferFailed.selector */
      0xf4b3b1bc00000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xc4
      dup3
      dup5
      add
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup3
      add
      mstore
      add
      mstore
      0xe4
      add
      swap1
      revert
        /* "src/types/Currency.sol":1765:4339  if (currency.isAddressZero()) {... */
    tag_27:
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x20
      0x00
      0x44
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      dup2
      swap5
      swap7
      dup3
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      swap6
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffffffffffffffffffffffffffffffffffffff
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      swap9
      dup8
      mload
      swap10
      dup11
      swap5
      0xa9059cbb00000000000000000000000000000000000000000000000000000000
      dup7
      mstore
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      dup6
      add
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x24
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      dup5
      add
      mstore
      gas
      call
      iszero(returndatasize)
      gt(returndatasize, 0x1f)
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x01
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      dup6
      mload
      eq
      and
      or
      and
      swap3
      dup3
      dup2
      mstore
      dup3
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x20
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      dup3
      add
      mstore
      add
      mstore
        /* "src/types/Currency.sol":4124:4132  !success */
      iszero
        /* "src/types/Currency.sol":4120:4329  if (!success) {... */
      tag_32
      jumpi
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      stop
        /* "src/types/Currency.sol":4120:4329  if (!success) {... */
    tag_32:
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      0x1f
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      returndatasize
      add
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      mload
      swap2
        /* "src/libraries/CustomRevert.sol":3710:3731  WrappedError.selector */
      0x90bfb86500000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
        /* "src/types/Currency.sol":2238:4012  assembly ("memory-safe") {... */
      0xa9059cbb00000000000000000000000000000000000000000000000000000000
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x24
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
      0x80
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x44
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
      dup1
      0xa0
      add
      0x64
      dup4
      add
      mstore
      returndatasize
      0x84
      dup4
      add
      mstore
      returndatasize
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup5
      add
      returndatacopy
        /* "src/types/Currency.sol":4268:4296  ERC20TransferFailed.selector */
      0xf27f64e400000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xc4
      dup3
      dup5
      add
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup3
      add
      mstore
      add
      mstore
      0xe4
      add
      swap1
      revert
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
    tag_5:
      jumpi(tag_17, callvalue)
      jumpi(tag_17, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x40))
      calldataload(0x04)
      0xffffffffffffffffffffffffffffffffffffffff
      dup2
      and
      swap2
      dup3
      dup3
      sub
      tag_17
      jumpi
      calldataload(0x24)
      swap2
      0xffffffffffffffff
      dup4
      gt
      tag_17
      jumpi
      calldatasize
      0x23
      dup5
      add
      slt
      iszero
      tag_17
      jumpi
      dup3
      0x04
      add
      calldataload
      swap1
      0xffffffffffffffff
      dup3
      gt
      tag_17
      jumpi
      calldatasize
      0x24
      dup4
      dup7
      add
      add
      gt
      tag_17
      jumpi
      0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0
      0x3f
      dup2
      0x1f
      dup6
      add
      and
      add
      and
      dup4
      add
      swap1
      dup4
      dup3
      lt
      0xffffffffffffffff
      dup4
      gt
      or
      tag_48
      jumpi
      0x00
      0x20
      dup2
      swap5
      dup3
      swap5
      0x40
      mstore
      dup1
      dup8
      mstore
      dup1
      0x24
      dup4
      dup10
      add
      swap10
      add
      dup10
      calldatacopy
      dup7
      add
      add
      mstore
        /* "src/libraries/Hooks.sol":6901:7017  assembly ("memory-safe") {... */
      dup5
      dup3
      dup6
      mload
      swap3
      gas
      call
        /* "src/libraries/Hooks.sol":7111:7119  !success */
      iszero
        /* "src/libraries/Hooks.sol":7107:7209  if (!success) CustomRevert.bubbleUpAndRevertWith(address(self), bytes4(data), HookCallFailed.selector) */
      tag_50
      jumpi
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      pop
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      mload
      swap1
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0
      0x3f
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      returndatasize
      add
      and
      dup3
      add
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      mstore
      returndatasize
      dup3
      mstore
      returndatasize
      swap1
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x20
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      dup4
      add
      swap2
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/Hooks.sol":7280:7784  assembly ("memory-safe") {... */
      dup4
      returndatacopy
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x20
      dup4
      mload
        /* "src/libraries/Hooks.sol":7914:7932  result.length < 32 */
      lt
        /* "src/libraries/Hooks.sol":7914:7982  result.length < 32 || result.parseSelector() != data.parseSelector() */
      swap2
      dup3
      iszero
      tag_52
      jumpi
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
    tag_53:
        /* "src/libraries/Hooks.sol":7910:8050  if (result.length < 32 || result.parseSelector() != data.parseSelector()) {... */
      pop
      pop
      tag_54
      jumpi
        /* "src/libraries/ParseBytes.sol":1104:1191  assembly ("memory-safe") {... */
      dup1
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffff
        /* "src/libraries/ParseBytes.sol":828:910  assembly ("memory-safe") {... */
      0x60
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/ParseBytes.sol":1104:1191  assembly ("memory-safe") {... */
      dup1
      swap5
      add
      mload
        /* "src/libraries/ParseBytes.sol":828:910  assembly ("memory-safe") {... */
      swap3
      add
      mload
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      dup4
      mload
      swap3
      dup4
      mstore
      and
      0x20
      dup3
      add
      mstore
      return
        /* "src/libraries/Hooks.sol":7910:8050  if (result.length < 32 || result.parseSelector() != data.parseSelector()) {... */
    tag_54:
        /* "src/libraries/Hooks.sol":7998:8026  InvalidHookResponse.selector */
      0x1e048e1d00000000000000000000000000000000000000000000000000000000
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/CustomRevert.sol":814:910  assembly ("memory-safe") {... */
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
      0x00
        /* "src/libraries/CustomRevert.sol":814:910  assembly ("memory-safe") {... */
      revert
        /* "src/libraries/Hooks.sol":7914:7982  result.length < 32 || result.parseSelector() != data.parseSelector() */
    tag_52:
        /* "src/libraries/ParseBytes.sol":563:648  assembly ("memory-safe") {... */
      mload
      swap1
      mload
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffffff00000000000000000000000000000000000000000000000000000000
      swap2
      dup3
      and
      swap2
      and
        /* "src/libraries/Hooks.sol":7936:7982  result.parseSelector() != data.parseSelector() */
      eq
      iszero
      swap1
      pop
        /* "src/libraries/Hooks.sol":7914:7982  result.length < 32 || result.parseSelector() != data.parseSelector() */
      dup3
      dup1
      jump(tag_53)
        /* "src/libraries/Hooks.sol":7107:7209  if (!success) CustomRevert.bubbleUpAndRevertWith(address(self), bytes4(data), HookCallFailed.selector) */
    tag_50:
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      mload
      swap1
      mload
      0xffffffff00000000000000000000000000000000000000000000000000000000
      dup2
      and
      swap2
      0x04
      dup2
      lt
      tag_56
      jumpi
        /* "src/libraries/Hooks.sol":7107:7209  if (!success) CustomRevert.bubbleUpAndRevertWith(address(self), bytes4(data), HookCallFailed.selector) */
    tag_57:
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      pop
      pop
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0xffffffff00000000000000000000000000000000000000000000000000000000
      0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0
      0x1f
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      returndatasize
      add
      and
      swap2
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x40
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      mload
      swap4
        /* "src/libraries/CustomRevert.sol":3710:3731  WrappedError.selector */
      0x90bfb86500000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup6
      mstore
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup6
      add
      mstore
      and
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x24
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      dup4
      add
      mstore
      0x80
      0x44
      dup4
      add
      mstore
      dup1
      0xa0
      add
      0x64
      dup4
      add
      mstore
      returndatasize
      0x84
      dup4
      add
      mstore
      returndatasize
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x00
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup5
      add
      returndatacopy
        /* "src/libraries/Hooks.sol":7185:7208  HookCallFailed.selector */
      0xa9e35b2f00000000000000000000000000000000000000000000000000000000
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xc4
      dup3
      dup5
      add
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
      0x04
        /* "src/libraries/CustomRevert.sol":3741:5165  assembly ("memory-safe") {... */
      0xa4
      dup3
      add
      mstore
      add
      mstore
      0xe4
      add
      swap1
      revert
        /* "research/network-risk/cycles/051/monad-memory-keccak-slot/harness/sol/Sites.sol":339:825  contract Sites {... */
    tag_56:
      0xffffffff00000000000000000000000000000000000000000000000000000000
      swap3
      pop
      dup3
      swap1
      0x04
      sub
      0x03
      shl
      shl
      and
      and
      dup3
      dup1
      jump(tag_57)
    tag_48:
      mstore(0x00, 0x4e487b7100000000000000000000000000000000000000000000000000000000)
      mstore(0x04, 0x41)
      revert(0x00, 0x24)
    tag_1:
      calldataload(0x04)
      swap1
      0xffffffffffffffffffffffffffffffffffffffff
      dup3
      and
      dup3
      sub
      tag_17
      jumpi
      jump	// out
    tag_2:
      calldataload(0x24)
      swap1
      0xffffffffffffffffffffffffffffffffffffffff
      dup3
      and
      dup3
      sub
      tag_17
      jumpi
      jump	// out

    auxdata: 0xa26469706673582212209dc8862323f26cb67409e4e1c3ceb9b115387ed2f873bc012a0aa3055c99712364736f6c634300081a0033
}


======= src/interfaces/IExtsload.sol:IExtsload =======
EVM assembly:


======= src/interfaces/IExttload.sol:IExttload =======
EVM assembly:


======= src/interfaces/IHooks.sol:IHooks =======
EVM assembly:


======= src/interfaces/IPoolManager.sol:IPoolManager =======
EVM assembly:


======= src/interfaces/IProtocolFees.sol:IProtocolFees =======
EVM assembly:


======= src/interfaces/external/IERC20Minimal.sol:IERC20Minimal =======
EVM assembly:


======= src/interfaces/external/IERC6909Claims.sol:IERC6909Claims =======
EVM assembly:


======= src/libraries/CurrencyDelta.sol:CurrencyDelta =======
EVM assembly:
    /* "src/libraries/CurrencyDelta.sol":304:1605  library CurrencyDelta {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/CurrencyDelta.sol":304:1605  library CurrencyDelta {... */
      0x00
      dup1
      revert

    auxdata: 0xa2646970667358221220b1ecca6a0defc902b41a7214de6743ba7c9f500d85cde55b1b7b8ae9acf320e064736f6c634300081a0033
}


======= src/libraries/CustomRevert.sol:CustomRevert =======
EVM assembly:
    /* "src/libraries/CustomRevert.sol":501:5173  library CustomRevert {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/CustomRevert.sol":501:5173  library CustomRevert {... */
      0x00
      dup1
      revert

    auxdata: 0xa264697066735822122076a11fe954ed143bb90903279099fe40324791f60235f936d4d88bd3eba2e27f64736f6c634300081a0033
}


======= src/libraries/Hooks.sol:Hooks =======
EVM assembly:
    /* "src/libraries/Hooks.sol":1039:16510  library Hooks {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/Hooks.sol":1039:16510  library Hooks {... */
      0x00
      dup1
      revert

    auxdata: 0xa2646970667358221220650a55698d1c1cc96a5171a321cbd8d18caaf51e3e44baa0640491f9ddc3475864736f6c634300081a0033
}


======= src/libraries/LPFeeLibrary.sol:LPFeeLibrary =======
EVM assembly:
    /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
      0x80
      dup1
      0x40
      mstore
      jumpi(tag_1, iszero(lt(calldatasize, 0x04)))
      0x00
      dup1
      revert
    tag_1:
      shr(0xe0, calldataload(0x00))
      swap1
      dup2
      0x3b01d64d
      eq
      tag_3
      jumpi
      pop
      dup1
      0x3fc48eba
      eq
      tag_5
      jumpi
      dup1
      0x6f95ebcf
      eq
      tag_7
      jumpi
      0xf26ef49d
      eq
      tag_9
      jumpi
      0x00
      dup1
      revert
    tag_9:
      jumpi(tag_11, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      0x20
      mload(0x40)
        /* "src/libraries/LPFeeLibrary.sol":552:560  0x800000 */
      0x800000
        /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
      dup2
      mstore
      return
    tag_11:
      0x00
      dup1
      revert
    tag_7:
      jumpi(tag_11, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      0x20
      mload(0x40)
        /* "src/libraries/LPFeeLibrary.sol":975:983  0xBFFFFF */
      0xbfffff
        /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
      dup2
      mstore
      return
    tag_5:
      jumpi(tag_11, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      0x20
      mload(0x40)
        /* "src/libraries/LPFeeLibrary.sol":1111:1118  1000000 */
      0x0f4240
        /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
      dup2
      mstore
      return
    tag_3:
      jumpi(tag_11, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      dup1
        /* "src/libraries/LPFeeLibrary.sol":819:827  0x400000 */
      0x400000
        /* "src/libraries/LPFeeLibrary.sol":166:3595  library LPFeeLibrary {... */
      0x20
      swap3
      mstore
      return

    auxdata: 0xa26469706673582212204b606cdb771b2bfa67daae2636167e40b831e5f24a00bbc12acbae86cbdabdde64736f6c634300081a0033
}


======= src/libraries/ParseBytes.sol:ParseBytes =======
EVM assembly:
    /* "src/libraries/ParseBytes.sol":369:1199  library ParseBytes {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/ParseBytes.sol":369:1199  library ParseBytes {... */
      0x00
      dup1
      revert

    auxdata: 0xa26469706673582212203850fcdec6a118125beed4a3721e7e78a22c42c0963044b8b6e074f808deffa464736f6c634300081a0033
}


======= src/libraries/SafeCast.sol:SafeCast =======
EVM assembly:
    /* "src/libraries/SafeCast.sol":201:2268  library SafeCast {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/libraries/SafeCast.sol":201:2268  library SafeCast {... */
      0x00
      dup1
      revert

    auxdata: 0xa264697066735822122043886fe96eaef08b443deed711e75569cab08120de5b3c0c424c4db56938723564736f6c634300081a0033
}


======= src/types/BalanceDelta.sol:BalanceDeltaLibrary =======
EVM assembly:
    /* "src/types/BalanceDelta.sol":1819:2338  library BalanceDeltaLibrary {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/types/BalanceDelta.sol":1819:2338  library BalanceDeltaLibrary {... */
      0x80
      dup1
      0x40
      mstore
      jumpi(tag_1, iszero(lt(calldatasize, 0x04)))
      0x00
      dup1
      revert
    tag_1:
      jumpi(tag_3, eq(0x91cb4669, shr(0xe0, calldataload(0x00))))
      0x00
      dup1
      revert
    tag_3:
      jumpi(tag_5, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      dup1
      0x00
      0x20
      swap3
      mstore
      return
    tag_5:
      0x00
      dup1
      revert

    auxdata: 0xa2646970667358221220233ce6ffc5a4e65ee214e472ef45c1e759fbae4b90d90ba5ba2b6ca48c51dfc964736f6c634300081a0033
}


======= src/types/BeforeSwapDelta.sol:BeforeSwapDeltaLibrary =======
EVM assembly:
    /* "src/types/BeforeSwapDelta.sol":688:1465  library BeforeSwapDeltaLibrary {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/types/BeforeSwapDelta.sol":688:1465  library BeforeSwapDeltaLibrary {... */
      0x80
      dup1
      0x40
      mstore
      jumpi(tag_1, iszero(lt(calldatasize, 0x04)))
      0x00
      dup1
      revert
    tag_1:
      jumpi(tag_3, eq(0x91cb4669, shr(0xe0, calldataload(0x00))))
      0x00
      dup1
      revert
    tag_3:
      jumpi(tag_5, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      dup1
      0x00
      0x20
      swap3
      mstore
      return
    tag_5:
      0x00
      dup1
      revert

    auxdata: 0xa264697066735822122066dd4e7c5bf8444421318d73d4e86845492f17acb56e652f5feaae6b0ccaeeeb64736f6c634300081a0033
}


======= src/types/Currency.sol:CurrencyLibrary =======
EVM assembly:
    /* "src/types/Currency.sol":1059:5457  library CurrencyLibrary {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/types/Currency.sol":1059:5457  library CurrencyLibrary {... */
      0x80
      dup1
      0x40
      mstore
      jumpi(tag_1, iszero(lt(calldatasize, 0x04)))
      0x00
      dup1
      revert
    tag_1:
      jumpi(tag_3, eq(0x66e79509, shr(0xe0, calldataload(0x00))))
      0x00
      dup1
      revert
    tag_3:
      jumpi(tag_5, slt(add(calldatasize, 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc), 0x00))
      dup1
      0x00
      0x20
      swap3
      mstore
      return
    tag_5:
      0x00
      dup1
      revert

    auxdata: 0xa2646970667358221220119d9379bc9a0fd404f6a4785732531187e736ad7314fe81f8ab7a62b71cf8b064736f6c634300081a0033
}


======= src/types/PoolId.sol:PoolIdLibrary =======
EVM assembly:
    /* "src/types/PoolId.sol":173:538  library PoolIdLibrary {... */
  0x80
  dup1
  0x40
  mstore
  jumpi(tag_1, callvalue)
  dataSize(sub_0)
  swap1
  dup2
  dataOffset(sub_0)
  dup3
  codecopy
  address
  dup2
  assignImmutable("0xcd5a02d485074f67d63783a7acdae578618045c23ccf47fa4e3f1a01c11714ad")
  return
tag_1:
  0x00
  dup1
  revert
stop

sub_0: assembly {
        /* "src/types/PoolId.sol":173:538  library PoolIdLibrary {... */
      0x00
      dup1
      revert

    auxdata: 0xa264697066735822122061551223d4e82b617089e1e2a98d3e5a756784a5cda8559a8b97816c5133d8c564736f6c634300081a0033
}

