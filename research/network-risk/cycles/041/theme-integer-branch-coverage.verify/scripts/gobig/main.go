package main
import ("encoding/json";"fmt";"math/big";"os")
type V struct{Op string `json:"op"`;Args []string `json:"args"`}
func s256(x *big.Int) *big.Int { y:=new(big.Int).Set(x); if y.Bit(255)==1 { y.Sub(y,new(big.Int).Lsh(big.NewInt(1),256)) }; return y }
func main(){ var f struct{Vectors []V `json:"vectors"`}; b,_:=os.ReadFile(os.Args[1]); json.Unmarshal(b,&f)
 m:=new(big.Int).Lsh(big.NewInt(1),256)
 for _,v:=range f.Vectors{ a:=make([]*big.Int,len(v.Args)); for i,s:=range v.Args{a[i],_=new(big.Int).SetString(s[2:],16)}
  r:=new(big.Int)
  switch v.Op{case "DIV": if a[1].Sign()!=0 {r.Quo(a[0],a[1])}
   case "MOD": if a[1].Sign()!=0 {r.Rem(a[0],a[1])}
   case "MUL": r.Mul(a[0],a[1])
   case "SDIV": if a[1].Sign()!=0 {r.Quo(s256(a[0]),s256(a[1]))}
   case "SMOD": if a[1].Sign()!=0 {r.Rem(s256(a[0]),s256(a[1]))}
   case "MULMOD": if a[2].Sign()!=0 {r.Mul(a[0],a[1]); r.Rem(r,a[2])}}
  r.Mod(r,m); fmt.Printf("0x%x\n",r)}}
