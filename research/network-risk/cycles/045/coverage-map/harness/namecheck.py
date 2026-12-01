import re,glob
for f in sorted(glob.glob('tree/test/**/*.sol',recursive=True)):
    s=open(f).read()
    for m in re.finditer(r'function\s+(test\w*)\s*\(',s):
        n=m.group(1)
        i=s.index('{',m.end()); d=0; j=i
        while True:
            c=s[j]
            if c=='{': d+=1
            elif c=='}':
                d-=1
                if d==0: break
            j+=1
        body=re.sub(r'//.*','',s[i:j])
        ln=s[:m.start()].count('\n')+1
        low=n.lower()
        promises_revert=re.search(r'revert|fail|cannot|reject|notallowed|unauthor|only|invalid|tooLarge|toolarge|misordered|overflow',low) and not re.search(r'doesnotrevert|noRevert|doesnt|succeed',low)
        if promises_revert and not re.search(r'expectRevert|vm\.expect|try |catch|assertFalse\(success|call\(',body):
            print('REVERT-NAME-NO-EXPECT',f[5:],ln,n)
        if re.search(r'succeed|doesnotrevert|works',low) and not re.search(r'assert|expect|\.expect|snapshot',body) :
            print('SUCCEEDS-NO-ASSERT',f[5:],ln,n)
