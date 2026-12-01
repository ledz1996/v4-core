import sys, time
sys.path.insert(0, '.')
from mybls import *
dst = b'QUUX-V01-CS02-with-BLS12381G2_XMD:SHA-256_SSWU_RO_'
vec = {b'': ((0x0141ebfbdca40eb85b87142e130ab689c673cf60f1a3e98d69335266f30d9b8d4ac44c1038e9dcdd5393faf5c41fb78a, 0x05cb8437535e20ecffaef7752baddf98034139c38452458baeefab379ba13dff5bf5dd71b72418717047f5b0f37da03d),
             (0x0503921d7f6a12805e72940b963c0cf3471c7b2a524950ca195d11062ee75ec076daf2d4bc358c4b190c0c98064fdd92, 0x12424ac32561493f3fe3c260708a12b7c620e7be00099a974e259ddc7d1f6395c3c811cdd19f1e8dbf3e9ecfdcbab8d6)),
       b'abc': ((0x02c2d18e033b960562aae3cab37a27ce00d80ccd5ba4b7fe0e7a210245129dbec7780ccc7954725f4168aff2787776e6, 0x139cddbccdc5e91b9623efd38c49f81a6f83f175e80b06fc374de9eb4b41dfe4ca3a230ed250fbe3a2acf73a41177fd8),
             (0x1787327b68159716a37440985269cf584bcb1e621d3a7202be6ea05c4cfe244aeb197642555a0645fb87bf7466b2ba48, 0x00aa65dae3c8d732d10ecd2c50f8a1baf3001578f71c694e03866e9f3d49ac1e1ce70dd94a733534f106d4cec0eddd16))}
u0_empty = (0x03dbc2cce174e91ba93cbb08f26b917f98194a2ea08d1cce75b2b9cc9f21689d80bd79b594a613d0a68eb807dfdc1cf8, 0x05a2acec64114845711a54199ea339abd125ba38253b70a92c876df10598bd1986b739cad67961eb94f7076511b3b39a)
print('u0 empty ok', hash_to_field_f2(b'', dst)[0] == u0_empty)
for m, pt in vec.items():
    print('h2c', m, hash_to_g2(m, dst) == pt)
# bilinearity on G2 generator derived from hash point (in G2 after cofactor clearing)
Q = hash_to_g2(b'x', dst)
print('Q order r', g2mul(Q, R) is None)
t = time.time()
a, b = 5, 7
print('e(aP,bQ)e(-abP,Q)==1', pairing_product_is_one([(g1mul(G1, a), g2mul(Q, b)), (g1mul(G1, R - a*b), Q)]))
print('negative control', pairing_product_is_one([(g1mul(G1, a), g2mul(Q, b)), (g1mul(G1, R - a*b + 1), Q)]))
print('secs', time.time() - t)
