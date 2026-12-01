/* keccak256 of each input line (hex, no 0x) -> one hex digest per line. Written for this cycle; original Keccak padding 0x01. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
static const uint64_t RC[24]={0x0000000000000001ULL,0x0000000000008082ULL,0x800000000000808aULL,0x8000000080008000ULL,0x000000000000808bULL,0x0000000080000001ULL,0x8000000080008081ULL,0x8000000000008009ULL,0x000000000000008aULL,0x0000000000000088ULL,0x0000000080008009ULL,0x000000008000000aULL,0x000000008000808bULL,0x800000000000008bULL,0x8000000000008089ULL,0x8000000000008003ULL,0x8000000000008002ULL,0x8000000000000080ULL,0x000000000000800aULL,0x800000008000000aULL,0x8000000080008081ULL,0x8000000000008080ULL,0x0000000080000001ULL,0x8000000080008008ULL};
static const int ROT[24]={1,3,6,10,15,21,28,36,45,55,2,14,27,41,56,8,25,43,62,18,39,61,20,44};
static const int PIL[24]={10,7,11,17,18,3,5,16,8,21,24,4,15,23,19,13,12,2,20,14,22,9,6,1};
#define ROL(x,n) (((x)<<(n))|((x)>>(64-(n))))
static void f(uint64_t s[25]){uint64_t bc[5],t;for(int r=0;r<24;r++){for(int i=0;i<5;i++)bc[i]=s[i]^s[i+5]^s[i+10]^s[i+15]^s[i+20];for(int i=0;i<5;i++){t=bc[(i+4)%5]^ROL(bc[(i+1)%5],1);for(int j=0;j<25;j+=5)s[j+i]^=t;}t=s[1];for(int i=0;i<24;i++){int j=PIL[i];uint64_t b=s[j];s[j]=ROL(t,ROT[i]);t=b;}for(int j=0;j<25;j+=5){for(int i=0;i<5;i++)bc[i]=s[j+i];for(int i=0;i<5;i++)s[j+i]^=(~bc[(i+1)%5])&bc[(i+2)%5];}s[0]^=RC[r];}}
static void k256(const uint8_t*in,size_t n,uint8_t out[32]){uint64_t s[25];memset(s,0,sizeof s);uint8_t blk[136];while(n>=136){for(int i=0;i<17;i++){uint64_t w;memcpy(&w,in+8*i,8);s[i]^=w;}f(s);in+=136;n-=136;}memset(blk,0,136);memcpy(blk,in,n);blk[n]^=0x01;blk[135]^=0x80;for(int i=0;i<17;i++){uint64_t w;memcpy(&w,blk+8*i,8);s[i]^=w;}f(s);memcpy(out,s,32);}
static int hv(int c){return c<='9'?c-'0':(c|32)-'a'+10;}
int main(void){size_t cap=1<<20;char*line=malloc(cap);uint8_t*buf=malloc(cap/2+1),o[32];while(fgets(line,cap,stdin)){size_t L=strlen(line);while(L&&(line[L-1]=='\n'||line[L-1]=='\r'))L--;size_t n=L/2;for(size_t i=0;i<n;i++)buf[i]=(hv(line[2*i])<<4)|hv(line[2*i+1]);k256(buf,n,o);for(int i=0;i<32;i++)printf("%02x",o[i]);printf("\n");fflush(stdout);}return 0;}
