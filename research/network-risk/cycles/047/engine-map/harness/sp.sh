#!/bin/bash
# usage: sp.sh URL REV DEST path...   (shallow, blobless, sparse; untrusted data, never executed)
url=$1; rev=$2; dest=$3; shift 3
rm -rf "$dest"; mkdir -p "$dest"; cd "$dest" || exit 1
git init -q && git remote add origin "$url" && git config core.sparseCheckout true
printf '%s\n' "$@" > .git/info/sparse-checkout
git fetch -q --depth 1 --filter=blob:none origin "$rev" 2>&1 | tail -2
git checkout -q FETCH_HEAD 2>&1 | tail -2
git rev-parse HEAD
