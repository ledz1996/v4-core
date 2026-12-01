#!/bin/bash
# Resolve short commit ids reported by web3_clientVersion against recent client history (blobless, depth-limited, commit objects only).
# usage: pin_short.sh repo depth "branch1 branch2" short1 short2 ...
repo=$1; depth=$2; branches=$3; shift 3; T=/tmp/claude-0/pin/$(echo $repo|tr / _); rm -rf $T; mkdir -p $T; cd $T; git init -q; git remote add origin https://github.com/$repo
for b in $branches; do timeout 900 git fetch -q --depth $depth --filter=blob:none origin "+refs/heads/$b:refs/remotes/origin/$b" 2>&1 | tail -1; done
for s in "$@"; do full=$(git rev-parse --verify -q "$s^{commit}"); if [ -n "$full" ]; then br=$(git branch -r --contains $full 2>/dev/null | tr -d ' ' | tr '\n' ','); echo "$repo $s -> $full date=$(git show -s --format=%cI $full) branches=$br"; else echo "$repo $s -> NOT FOUND in depth $depth of [$branches]"; fi; done
rm -rf $T
