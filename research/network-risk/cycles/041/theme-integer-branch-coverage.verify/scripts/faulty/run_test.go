package uint256
import ("bufio";"fmt";"os";"strings";"testing";"encoding/json")
func h(s string) *Int { z,err:=FromHex("0x"+strings.TrimLeft(strings.TrimPrefix(s,"0x"),"0")); if err!=nil { if strings.TrimLeft(strings.TrimPrefix(s,"0x"),"0")=="" {return new(Int)}; panic(err)}; return z }
func ev(op string,a []*Int) *Int { z:=new(Int); switch op{case "DIV": z.Div(a[0],a[1]); case "MOD": z.Mod(a[0],a[1]); case "MULMOD": z.MulMod(a[0],a[1],a[2]); case "MUL": z.Mul(a[0],a[1]); case "SDIV": z.SDiv(a[0],a[1]); case "SMOD": z.SMod(a[0],a[1]); case "ADDMOD": z.AddMod(a[0],a[1],a[2]); default: return nil}; return z }
func runFile(vec, exp string) (n, diff int) {
 f,_:=os.Open(vec); e,_:=os.Open(exp); sv:=bufio.NewScanner(f); se:=bufio.NewScanner(e); sv.Buffer(make([]byte,1<<20),1<<20)
 for sv.Scan(){ se.Scan(); line:=strings.TrimSpace(strings.SplitN(sv.Text(),"#",2)[0]); if line==""{continue}; fs:=strings.Fields(line)
  a:=[]*Int{}; for _,x:=range fs[1:]{a=append(a,h(x))}; z:=ev(fs[0],a); if z==nil {continue}; n++
  want:=strings.TrimSpace(se.Text()); if z.Hex()!=h(want).Hex() {diff++} }
 return }
func TestRun(t *testing.T){
 for _,on:=range []bool{false,true}{ FaultOn=on; Fired=0; Conj=0
  for _,p:=range [][2]string{{os.Getenv("W")+"/vectors/new-vectors.txt",os.Getenv("W")+"/vectors/new-vectors.expected.txt"},{os.Getenv("W")+"/vectors/battery-old.txt",os.Getenv("W")+"/out/battery-old.expected.txt"}}{
   Fired=0; Conj=0; n,d:=runFile(p[0],p[1]); fmt.Println("fault",on,p[0][strings.LastIndex(p[0],"/")+1:],"vectors",n,"differ",d,"conjunction(overflow arm + add-back)",Conj,"fired",Fired) }
  // my own vectors
  b,_:=os.ReadFile(os.Getenv("MYV")); var mv struct{Vectors []struct{Op string `json:"op"`;Args []string `json:"args"`} `json:"vectors"`}; json.Unmarshal(b,&mv)
  Fired=0;Conj=0; c:=FaultOn; FaultOn=false; ref:=[]string{}; for _,v:=range mv.Vectors{a:=[]*Int{};for _,x:=range v.Args{a=append(a,h(x))}; ref=append(ref,ev(v.Op,a).Hex())}; FaultOn=c
  Fired=0;Conj=0; d:=0; for i,v:=range mv.Vectors{a:=[]*Int{};for _,x:=range v.Args{a=append(a,h(x))}; if ev(v.Op,a).Hex()!=ref[i]{d++}}
  fmt.Println("fault",on,"verifier vectors.json",len(mv.Vectors),"differ",d,"conjunction",Conj,"fired",Fired)
 }}
