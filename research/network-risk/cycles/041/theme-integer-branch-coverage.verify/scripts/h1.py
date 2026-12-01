import zipfile,hashlib,base64,sys
z=zipfile.ZipFile(sys.argv[1]); names=sorted(n for n in z.namelist() if not n.endswith('/'))
s=''.join('%s  %s\n'%(hashlib.sha256(z.read(n)).hexdigest(),n) for n in names)
print('h1:'+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode())
