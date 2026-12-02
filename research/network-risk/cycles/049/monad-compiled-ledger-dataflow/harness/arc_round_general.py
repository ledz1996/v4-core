# Exact arithmetic: generalized self-made round on Arc face (U = 1e12 wei per face unit), any starting PM native N0.
import json
U=10**12
def rnd(N0):
    r=N0%U; N=N0-(r+1); a=r+1      # take(native, r+1)
    s=N//U                          # sync(face)
    N+=1; a-=1                      # SELFDESTRUCT push 1 wei
    c=N//U-s                        # settle(): face credit
    N-=c*U; a+=c*U                  # take(face, c) -> c*1e12 wei native leaves PM
    N+=r+1; a-=r+1                  # settle{value:r+1} closes native delta
    return {"N0":N0,"credit":c,"pm_loss":N0-N,"attacker_net_before_gas":a}
cases=[0x241d5aec19ab1fe7d5ae7,10**24,10**24+5,10**24+U-1,7*U,U]
print(json.dumps([rnd(x) for x in cases],indent=1))
# negative control: no push -> credit 0, loss 0
N0=10**24+5; r=N0%U; N=N0-(r+1); s=N//U; print(json.dumps({"negctl_no_push_credit":N//U-s}))
