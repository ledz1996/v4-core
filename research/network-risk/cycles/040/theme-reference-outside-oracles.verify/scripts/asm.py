"""A small EVM assembler written for this verification (no code shared with
tools/opdiff/evm.py). Source is a whitespace separated token list:
  NAME            an opcode mnemonic
  #<int>          smallest PUSH of the value (decimal or 0x hex)
  #<n>:<int>      PUSHn of the value
  :label          a JUMPDEST with a name
  @label          PUSH2 of the label's offset
"""
OP = {'STOP': 0x00, 'ADD': 0x01, 'MUL': 0x02, 'SUB': 0x03, 'DIV': 0x04, 'SDIV': 0x05, 'MOD': 0x06, 'SMOD': 0x07, 'ADDMOD': 0x08,
      'MULMOD': 0x09, 'EXP': 0x0a, 'SIGNEXTEND': 0x0b, 'LT': 0x10, 'GT': 0x11, 'SLT': 0x12, 'SGT': 0x13, 'EQ': 0x14, 'ISZERO': 0x15,
      'AND': 0x16, 'OR': 0x17, 'XOR': 0x18, 'NOT': 0x19, 'BYTE': 0x1a, 'SHL': 0x1b, 'SHR': 0x1c, 'SAR': 0x1d, 'KECCAK256': 0x20,
      'ADDRESS': 0x30, 'BALANCE': 0x31, 'CALLER': 0x33, 'CALLVALUE': 0x34, 'CALLDATALOAD': 0x35, 'CALLDATASIZE': 0x36,
      'CALLDATACOPY': 0x37, 'CODESIZE': 0x38, 'CODECOPY': 0x39, 'RETURNDATASIZE': 0x3d, 'RETURNDATACOPY': 0x3e, 'SELFBALANCE': 0x47,
      'POP': 0x50, 'MLOAD': 0x51, 'MSTORE': 0x52, 'MSTORE8': 0x53, 'SLOAD': 0x54, 'SSTORE': 0x55, 'JUMP': 0x56, 'JUMPI': 0x57,
      'PC': 0x58, 'MSIZE': 0x59, 'GAS': 0x5a, 'JUMPDEST': 0x5b, 'TLOAD': 0x5c, 'TSTORE': 0x5d, 'MCOPY': 0x5e, 'PUSH0': 0x5f,
      'CALL': 0xf1, 'RETURN': 0xf3, 'DELEGATECALL': 0xf4, 'STATICCALL': 0xfa, 'REVERT': 0xfd, 'INVALID': 0xfe}
for _i in range(1, 17):
    OP['DUP%d' % _i] = 0x7f + _i; OP['SWAP%d' % _i] = 0x8f + _i


def asm(src):
    out = bytearray(); labels = {}; fix = []
    for tok in src.split():
        if tok.startswith(':'):
            labels[tok[1:]] = len(out); out.append(0x5b)
        elif tok.startswith('@'):
            out.append(0x61); fix.append((len(out), tok[1:])); out += b'\x00\x00'
        elif tok.startswith('#'):
            body = tok[1:]
            if ':' in body:
                n, v = body.split(':'); n = int(n); v = int(v, 0)
            else:
                v = int(body, 0); n = max(1, (v.bit_length() + 7) // 8)
            out.append(0x5f + n); out += v.to_bytes(n, 'big')
        else:
            out.append(OP[tok])
    for pos, name in fix:
        out[pos:pos + 2] = labels[name].to_bytes(2, 'big')
    return bytes(out)
