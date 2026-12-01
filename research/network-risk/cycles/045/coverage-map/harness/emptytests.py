import re,glob,sys
for f in sorted(glob.glob('tree/test/**/*.sol',recursive=True)):
    s=open(f).read()
    for m in re.finditer(r'function\s+((?:test|invariant|check)\w*)\s*\(',s):
        i=s.index('{',m.end()); d=0; j=i
        while True:
            c=s[j]
            if c=='{': d+=1
            elif c=='}':
                d-=1
                if d==0: break
            j+=1
        body=s[i:j]
        code=re.sub(r'//.*','',body)
        has=re.search(r'assert|expectRevert|expectEmit|\.expect|assertEq|vm\.expect|require\(|revert|snapshotGas|Assert',code)
        if not has:
            ln=s[:m.start()].count('\n')+1
            print(f[5:],ln,m.group(1),len(code.strip().split('\n')))
