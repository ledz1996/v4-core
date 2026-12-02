"""EVM side of the runtime-call check: for each opcode the Emitter method (emitter.hpp), the roles of the operands in
pop order (top of stack first) as the EVM defines them, and whether a result is pushed.  Written from the EVM
definition, not from the C++ signatures; z3_rtcall.py and block_replay.py compare it with the signatures read by
rtsig.py."""
# EVM: operands in pop order (top of stack first), and whether a result is pushed.
OPSPEC = {
    "KECCAK256": ("sha3", ["offset", "size"], True),
    "CALL": ("call", ["gas", "address", "value", "args_offset", "args_size", "ret_offset", "ret_size"], True),
    "STATICCALL": ("staticcall", ["gas", "address", "args_offset", "args_size", "ret_offset", "ret_size"], True),
    "DELEGATECALL": ("delegatecall", ["gas", "address", "args_offset", "args_size", "ret_offset", "ret_size"], True),
    "TLOAD": ("tload", ["key"], True),
    "TSTORE": ("tstore", ["key", "val"], False),
    "SLOAD": ("sload", ["key"], True),
    "SSTORE": ("sstore", ["key", "value"], False),
    "RETURNDATACOPY": ("returndatacopy", ["dest_offset", "offset", "size"], False),
    "MCOPY": ("mcopy", ["dst", "src", "size"], False),
    "CALLDATACOPY": ("calldatacopy", ["dest_offset", "offset", "size"], False),
    "CODECOPY": ("codecopy", ["dest_offset", "offset", "size"], False),
    "LOG0": ("log0", ["offset", "size"], False),
    "LOG1": ("log1", ["offset", "size", "topic1"], False),
    "LOG2": ("log2", ["offset", "size", "topic1", "topic2"], False),
    "LOG3": ("log3", ["offset", "size", "topic1", "topic2", "topic3"], False),
    "LOG4": ("log4", ["offset", "size", "topic1", "topic2", "topic3", "topic4"], False),
    "SELFBALANCE": ("selfbalance", [], True),
    "BALANCE": ("balance", ["address"], True),
    "EXTCODESIZE": ("extcodesize", ["address"], True),
    "EXTCODEHASH": ("extcodehash", ["address"], True),
}

