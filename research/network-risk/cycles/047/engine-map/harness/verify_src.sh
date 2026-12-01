#!/bin/bash
# Re-fetch every saved handler file at its recorded commit (sparse, blobless, depth 1) and compare bytes.
# usage: verify_src.sh  -> prints per-dir: same/diff/missing counts
W=/home/user/v4-core/research/network-risk/cycles/047/engine-map
S=$W/src; T=/tmp/claude-0/verify; mkdir -p $T
row(){ # dir repo commit prefix
  d=$1; repo=$2; c=$3; pre=$4; tgt=$T/$d
  files=$(cd $S/$d && find . -type f ! -name SOURCE.txt | sed 's#^\./##')
  paths=$(for f in $files; do echo "/$pre$f"; done)
  rm -rf $tgt; mkdir -p $tgt; (cd $tgt && git init -q && git remote add origin https://github.com/$repo && git config core.sparseCheckout true && printf '%s\n' $paths > .git/info/sparse-checkout && timeout 600 git fetch -q --depth 1 --filter=blob:none origin $c && git checkout -q FETCH_HEAD) 2>&1 | tail -1
  head=$(cd $tgt && git rev-parse HEAD 2>/dev/null)
  same=0; diff=0; miss=0; dl=""
  for f in $files; do if [ ! -f "$tgt/$pre$f" ]; then miss=$((miss+1)); dl="$dl M:$f"; elif cmp -s "$S/$d/$f" "$tgt/$pre$f"; then same=$((same+1)); else diff=$((diff+1)); dl="$dl D:$f"; fi; done
  echo "$d repo=$repo head=$head same=$same diff=$diff missing=$miss $dl"
  rm -rf $tgt
}
row bor-v2.13.0-beta2@6976194f9eef 0xPolygon/bor 6976194f9eef8bee1613b8964f72169ae9dbfb66 ""
row bsc-v1.8.2@54afaff4da31 bnb-chain/bsc 54afaff4da31ac9e49ba646a4f65104edac5a2f3 ""
row nitro-geth-fork@0e446032d5b5 OffchainLabs/go-ethereum 0e446032d5b559aae5f45b4a49a630d17dabdcd6 ""
row libevm-avalanche@d398bc4dbe41 ava-labs/libevm d398bc4dbe412582a1eef24dee3262cab510777c ""
row celo-revm-fork-38.0.0@bd28f9420c25 celo-org/revm bd28f9420c250df2a5c4a6d8103b51ae06b5c222 ""
row revm-interpreter-35.0.1@d62933180e44 bluealloy/revm d62933180e442319a93991fe4070dbeb466ef222 ""
row revm-interpreter-37.0.3@bf2ce7197ad0 bluealloy/revm bf2ce7197ad072a6f5f7416be07813ac99510b93 ""
row revm-interpreter-42.0.0@bc8ab332e528 bluealloy/revm bc8ab332e528ae8ac3db651a38fc60d30f6f22db ""
row revm-interpreter-43.0.2@6b2e655b91f2 bluealloy/revm 6b2e655b91f21c3a21770bed78def5b379ed1d17 ""
row evm2@66687c18b34d DaniPopes/evm2 66687c18b34d3bdbb899f5eb7605070615c03475 "crates/"
row evm2-tempo@7c9f3b6deb23 DaniPopes/evm2 7c9f3b6deb23005fc84596ba1b13a6492d942014 "crates/"
row mega-evm-v1.7.4@cdcc66e4a29b megaeth-labs/mega-evm cdcc66e4a29ba4655d37d79d22f1f23b4bda44c4 ""
row op-revm-20.0.0+alloy-op-evm-0.32.0@f3c48c1da111 ethereum-optimism/optimism f3c48c1da1119dcacdd824798737b26e3998a1e2 ""
row monad-vm@2690448babba category-labs/monad 2690448babbf78f664611aa7c4382446ad1a174e ""
row intx-0.12.0@48870fa889d7 chfast/intx 48870fa889d7be2c6d0fc737c95a4f300d54db8c "include/intx/"
row uint256-v1.2.4@f24ed59bea89 holiman/uint256 f24ed59bea89c23941cf073aeb3f702514f3b371 ""
row uint256-v1.3.2@a17fcfb6f8b0 holiman/uint256 a17fcfb6f8b0245533928fa96aace2cd4c2e9b18 ""
row celo-op-geth-celo-rebase-19@c69d62ac387b celo-org/op-geth c69d62ac387bd3f90e76ce13702cf3f781ec0faa ""
row tempo-v1.19.2@c0c937211e0d tempoxyz/tempo c0c937211e0d48dff569c0855931b1645207ddd8 ""
row reth-v2.11.0@b9abbcc1b982 paradigmxyz/reth b9abbcc1b982755baa9021e6874e2e58936ca65f ""
row arc-node-v0.8.6@b11795567992 circlefin/arc-node b11795567992a7bf51e7f538ae37e7f19d076e13 ""
for v in 1.18.0@95594bdc3b8a7b3ef84abfe61ef1932dfe576f37 1.19.0@e617c1d30af1b0a4189ec17d0c475bb711845b9a 1.20.0@0fccc1071272affc25d50887c24a9f9a97b746f4 1.20.1@8a242035914783682b9e6a4bc87e0d65221bff77 1.21.1@be3f8050d63d92a4c9f206d5a083ec538f9c6d58; do
  row ruint-${v%@*}@$(echo ${v#*@}|cut -c1-12) recmo/uint ${v#*@} "src/" 2>/dev/null
done
