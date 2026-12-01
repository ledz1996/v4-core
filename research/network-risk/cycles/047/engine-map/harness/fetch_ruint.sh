#!/bin/bash
W=/home/user/v4-core/research/network-risk/cycles/047/engine-map
v=$1
T=$W/clones/_ruint_$v
c=$($W/harness/sp.sh https://github.com/recmo/uint v$v $T /src/mul.rs /src/div.rs /src/modular.rs /src/pow.rs /src/bits.rs /src/add.rs /src/algorithms | tail -1)
D=$W/src/ruint-$v@${c:0:12}; rm -rf $D; mkdir -p $D
cd $T/src; for f in mul.rs div.rs modular.rs pow.rs bits.rs add.rs algorithms; do [ -e $f ] && cp -r --parents $f $D/; done
echo "https://github.com/recmo/uint (alloy-rs/ruint) tag v$v commit $c" > $D/SOURCE.txt
rm -rf $T; echo $D $(find $D -type f | wc -l)
