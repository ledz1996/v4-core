package uint256
import ("encoding/json";"fmt";"math/big";"os";"math/rand";"testing")
type Mod struct{M string `json:"m"`;Cat string `json:"cat"`;XY [][]string `json:"xy"`}
func fromHex(s string) *Int { z,_:=FromHex(s); return z }
func TestDrive(t *testing.T){
 b,_:=os.ReadFile(os.Getenv("MODS")); var mods []Mod; json.Unmarshal(b,&mods)
 cats:=map[string]map[int][2]int{}
 // baseline polarity counts per category, and which moduli take each polarity
 takes:=map[int][]int{}
 for i,md:=range mods{ for k:=range Cnt{ Cnt[k][0],Cnt[k][1]=0,0 }; Reciprocal(fromHex(md.M))
  c:=md.Cat; if len(c)>3 && c[:3]=="src" {c="src"}
  if cats[c]==nil {cats[c]=map[int][2]int{}}
  for k,v:=range Cnt{ x:=cats[c][k]; x[0]+=v[0]; x[1]+=v[1]; cats[c][k]=x
   rare:= (k==158||k==274||k==275||k==276||k==277) && v[0]>0 || (k==283||k==284) && v[1]>0
   if rare { takes[k]=append(takes[k],i) } } }
 for c,m:=range cats { fmt.Println("polarity counts",c,m) }
 for k,l:=range takes { ex:=[]string{}; for j,i:=range l { if j<3 {ex=append(ex,mods[i].M+" "+mods[i].Cat)} }; fmt.Println("rare polarity at",k,"taken by",len(l),"moduli e.g.",ex) }
 two:=new(big.Int).Lsh(big.NewInt(1),256)
 r:=rand.New(rand.NewSource(4144))
 for _,f:=range []int{0,158,-158,274,275,276,277,278,283,284}{
  Fault=f; diff:=map[string]int{}; hung:=map[string]int{}; n:=0; MaxSeen=0
  for _,md:=range mods{ c:=md.Cat; if len(c)>3 && c[:3]=="src" {c="src"}
   m:=fromHex(md.M); bm,_:=new(big.Int).SetString(md.M[2:],16)
   xy:=append([][]string{},md.XY...)
   for j:=0;j<3;j++{ a:=new(big.Int).Rand(r,two); bb:=new(big.Int).Rand(r,two); xy=append(xy,[]string{"0x"+a.Text(16),"0x"+bb.Text(16)})}
   xy=append(xy,[]string{"0x"+new(big.Int).Sub(bm,big.NewInt(1)).Text(16),"0x"+new(big.Int).Sub(two,big.NewInt(1)).Text(16)})
   for _,p:=range xy{ x:=fromHex(p[0]); y:=fromHex(p[1]); Hung=false
    if x.IsZero()||y.IsZero() {continue}
    got:=new(Int).MulMod(x,y,m); n++
    bx,_:=new(big.Int).SetString(p[0][2:],16); by,_:=new(big.Int).SetString(p[1][2:],16)
    want:=new(big.Int).Mul(bx,by); want.Mod(want,bm)
    if Hung {hung[c]++} else if got.ToBig().Cmp(want)!=0 {diff[c]++} } }
  fmt.Println("fault",f,"mulmods",n,"wrong",diff,"hung(>65536 loops)",hung,"maxLoops",MaxSeen)
 }
}
