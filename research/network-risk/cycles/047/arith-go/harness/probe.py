# Probe plumbing (my own): ABI encoding for the SrcProbe functions, local model runs, JSON-RPC bodies.
import json, os, sys
import evm, u256go as G
HERE = os.path.dirname(os.path.abspath(__file__))
SURF = os.path.normpath(os.path.join(HERE, '..', '..', 'surface-map', 'results'))
CODE_HEX = open(os.path.join(SURF, 'SrcProbe.runtime.hex')).read().strip()
if CODE_HEX.startswith('0x'):
    CODE_HEX = CODE_HEX[2:]
CODE = bytes.fromhex(CODE_HEX)
ABI = {f['name']: f for f in json.load(open(os.path.join(SURF, 'SrcProbe.abi.json'))) if f['type'] == 'function'}
SCRATCH = '0x00000000000000000000000000000000b0b0cafe'
M256 = (1 << 256) - 1


def selector(name):
    f = ABI[name]
    sig = '%s(%s)' % (name, ','.join(i['type'] for i in f['inputs']))
    return evm.keccak256(sig.encode())[:4], sig


def enc_word(t, v):
    if t == 'bool':
        v = 1 if v else 0
    if t.startswith('int') and v < 0:
        v += 1 << 256
    assert 0 <= v <= M256, (t, v)
    return v.to_bytes(32, 'big')


def calldata(name, args, raw=False):
    """raw=True: args are raw 256-bit words (dirty-bit tests). Supports static words and one-level T[] arrays."""
    f = ABI[name]
    sel, _ = selector(name)
    assert len(args) == len(f['inputs']), (name, args)
    head = b''
    tail = b''
    nhead = 32 * len(args)
    for i, a in zip(f['inputs'], args):
        t = i['type']
        if t.endswith('[]'):
            head += (nhead + len(tail)).to_bytes(32, 'big')
            tail += len(a).to_bytes(32, 'big') + b''.join(enc_word(t[:-2], x) for x in a)
        elif t == 'bytes':
            head += (nhead + len(tail)).to_bytes(32, 'big')
            tail += len(a).to_bytes(32, 'big') + a + b'\x00' * ((32 - len(a) % 32) % 32)
        else:
            head += (a & M256).to_bytes(32, 'big') if raw else enc_word(t, a)
    return sel + head + tail


def model(name, args, ops, trace=None, raw=False):
    kind, data = evm.run(CODE, calldata(name, args, raw), ops, trace=trace)
    return kind, data.hex()


def decode(name, hexdata):
    f = ABI[name]
    out = []
    b = bytes.fromhex(hexdata)
    for k, o in enumerate(f['outputs']):
        w = int.from_bytes(b[32 * k:32 * k + 32], 'big')
        if o['type'].startswith('int') and w >> 255:
            w -= 1 << 256
        out.append(w)
    return out


def rpc_body(name, args, block='latest', rid=1, raw=False, to=SCRATCH):
    return {"jsonrpc": "2.0", "id": rid, "method": "eth_call",
            "params": [{"to": to, "data": '0x' + calldata(name, args, raw).hex()}, block, {to: {"code": '0x' + CODE_HEX}}]}
