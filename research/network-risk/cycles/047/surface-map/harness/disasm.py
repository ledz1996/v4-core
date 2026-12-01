import sys,json,collections
OPS={0:'STOP',1:'ADD',2:'MUL',3:'SUB',4:'DIV',5:'SDIV',6:'MOD',7:'SMOD',8:'ADDMOD',9:'MULMOD',0xa:'EXP',0xb:'SIGNEXTEND',0x10:'LT',0x11:'GT',0x12:'SLT',0x13:'SGT',0x14:'EQ',0x15:'ISZERO',0x16:'AND',0x17:'OR',0x18:'XOR',0x19:'NOT',0x1a:'BYTE',0x1b:'SHL',0x1c:'SHR',0x1d:'SAR',0x20:'KECCAK256',0x30:'ADDRESS',0x31:'BALANCE',0x32:'ORIGIN',0x33:'CALLER',0x34:'CALLVALUE',0x35:'CALLDATALOAD',0x36:'CALLDATASIZE',0x37:'CALLDATACOPY',0x38:'CODESIZE',0x39:'CODECOPY',0x3a:'GASPRICE',0x3b:'EXTCODESIZE',0x3c:'EXTCODECOPY',0x3d:'RETURNDATASIZE',0x3e:'RETURNDATACOPY',0x3f:'EXTCODEHASH',0x40:'BLOCKHASH',0x41:'COINBASE',0x42:'TIMESTAMP',0x43:'NUMBER',0x44:'PREVRANDAO',0x45:'GASLIMIT',0x46:'CHAINID',0x47:'SELFBALANCE',0x48:'BASEFEE',0x49:'BLOBHASH',0x4a:'BLOBBASEFEE',0x50:'POP',0x51:'MLOAD',0x52:'MSTORE',0x53:'MSTORE8',0x54:'SLOAD',0x55:'SSTORE',0x56:'JUMP',0x57:'JUMPI',0x58:'PC',0x59:'MSIZE',0x5a:'GAS',0x5b:'JUMPDEST',0x5c:'TLOAD',0x5d:'TSTORE',0x5e:'MCOPY',0x5f:'PUSH0',0xf0:'CREATE',0xf1:'CALL',0xf2:'CALLCODE',0xf3:'RETURN',0xf4:'DELEGATECALL',0xf5:'CREATE2',0xfa:'STATICCALL',0xfd:'REVERT',0xfe:'INVALID',0xff:'SELFDESTRUCT'}
for i in range(1,33): OPS[0x5f+i]='PUSH%d'%i
for i in range(1,17): OPS[0x7f+i]='DUP%d'%i; OPS[0x8f+i]='SWAP%d'%i
for i in range(0,5): OPS[0xa0+i]='LOG%d'%i
def disasm(code):
    i=0;out=[]
    while i<len(code):
        b=code[i];n=OPS.get(b,'UNKNOWN_%02x'%b);d=b''
        if 0x60<=b<=0x7f:
            k=b-0x5f;d=code[i+1:i+1+k];
        out.append((i,n,d.hex()));i+=1+len(d)
    return out
if __name__=='__main__':
    code=bytes.fromhex(open(sys.argv[1]).read().strip().replace('0x',''))
    L=int.from_bytes(code[-2:],'big'); full=len(code)
    code=code[:-(L+2)]  # strip solc CBOR trailer (data, not code)
    ins=disasm(code)
    cnt=collections.Counter(n for _,n,_ in ins)
    json.dump({'codesize_total':full,'codesize_code_without_cbor_trailer':len(code),'cbor_trailer_len':L,'instructions':len(ins),'opcodes':dict(sorted(cnt.items(),key=lambda x:-x[1]))},open(sys.argv[2],'w'),indent=1)
    with open(sys.argv[2].replace('.json','.asm'),'w') as f:
        for pc,n,d in ins: f.write(f"{pc:05x} {n} {d}\n")
    print(len(code),len(ins)); print(dict(sorted(cnt.items(),key=lambda x:-x[1])))
