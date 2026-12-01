/* Exhaustive check of one udivremKnuth step (holiman/uint256 v1.3.2 uint256.go:481-511 with addTo :443, subMulTo :454)
   transcribed at limb width WB bits, n divisor limbs. Checks: carry out of addTo is 1 whenever add-back runs, and the step result
   is exact (top limb 0, remainder < d, W = q*d + r). FAULT=1 forces the carry to 0 to show the check can fail. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
typedef unsigned __int128 u128;
int main(int argc,char**argv){int WB=atoi(argv[1]),n=atoi(argv[2]),FAULT=argc>3?atoi(argv[3]):0;
 uint64_t b=1ull<<WB,mask=b-1; u128 cnt=0,ab=0,c0=0,bad=0;
 uint64_t dmin=(b>>1); for(int i=1;i<n;i++)dmin*=b; uint64_t dmax=1; for(int i=0;i<n;i++)dmax*=b;
 uint64_t wmax=dmax*b;
 for(uint64_t D=dmin;D<dmax;D++){ uint64_t d[8];uint64_t t=D;for(int i=0;i<n;i++){d[i]=t&mask;t>>=WB;}
  uint64_t dh=d[n-1],dl=d[n-2];
  for(uint64_t Wv=0;Wv<wmax;Wv++){ if((Wv>>WB)>=D) { Wv=((Wv>>WB)+0)*0+wmax; break;} /* invariant top n limbs < d; Wv increasing so break */
   uint64_t u[9];t=Wv;for(int i=0;i<=n;i++){u[i]=t&mask;t>>=WB;}
   uint64_t u2=u[n],u1=u[n-1],u0=u[n-2],qhat,rhat;
   if(u2>=dh) qhat=mask; else { uint64_t num=u2*b+u1; qhat=num/dh; rhat=num%dh; uint64_t p=qhat*dl,ph=p>>WB,pl=p&mask; if(ph>rhat||(ph==rhat&&pl>u0)) qhat--; }
   uint64_t borrow=0,x[9]; for(int i=0;i<=n;i++)x[i]=u[i];
   for(int i=0;i<n;i++){ uint64_t s=(x[i]-borrow)&mask,c1=x[i]<borrow; uint64_t p=d[i]*qhat,ph=p>>WB,pl=p&mask; uint64_t tt=(s-pl)&mask,c2=s<pl; x[i]=tt; borrow=ph+c1+c2; }
   uint64_t top=(u2-borrow)&mask; int addback=u2<borrow;
   if(addback){ ab++; qhat--; uint64_t carry=0; for(int i=0;i<n;i++){ uint64_t s=x[i]+d[i]+carry; x[i]=s&mask; carry=s>>WB; }
     if(FAULT) carry=0; if(carry==0) c0++; top=(top+carry)&mask; }
   uint64_t r=0; for(int i=n-1;i>=0;i--) r=r*b+x[i];
   cnt++; if(top!=0||r>=D||(u128)qhat*D+r!=Wv) bad++;
  }
 }
 printf("WB=%d n=%d fault=%d steps=%llu addback=%llu carry0=%llu wrong=%llu\n",WB,n,FAULT,(unsigned long long)cnt,(unsigned long long)ab,(unsigned long long)c0,(unsigned long long)bad);}
