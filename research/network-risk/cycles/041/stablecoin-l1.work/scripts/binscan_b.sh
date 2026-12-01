#!/bin/sh
# Method B. Shares no code with binscan.py: paths found with grep over the file, lockfile parsed with awk. The count inside
# .rodata alone (offsets from readelf, bytes cut with dd) is printed too: the arm64 build keeps most path strings outside it.
# usage: binscan_b.sh <binary> <Cargo.lock> <outdir>
set -e
B="$1"; L="$2"; O="$3"; mkdir -p "$O"
set -- $(readelf -S -W "$B" | awk '$2==".rodata"{print $5, $6} $3==".rodata"{print $6, $7}')
OFF=$((0x$1)); SIZE=$((0x$2))
dd if="$B" bs=4096 skip=$((OFF/4096)) count=$(((SIZE+4095)/4096)) 2>/dev/null > "$O/rodata.bin"
RO=$(LC_ALL=C grep -a -o -E 'index\.crates\.io-[0-9a-f]{16}/[A-Za-z0-9_-]+-[0-9]+\.[0-9]+\.[0-9]+[-+0-9A-Za-z.]*/' "$O/rodata.bin" | sort -u | wc -l)
LC_ALL=C grep -a -o -E 'index\.crates\.io-[0-9a-f]{16}/[A-Za-z0-9_-]+-[0-9]+\.[0-9]+\.[0-9]+[-+0-9A-Za-z.]*/' "$B" | sed -E 's#index\.crates\.io-[0-9a-f]{16}/##; s#/$##' | sort -u > "$O/b_registry.txt"
LC_ALL=C grep -a -o -E 'git/checkouts/[A-Za-z0-9_-]+-[0-9a-f]{16}/[0-9a-f]{7}/' "$B" | sed -E 's#git/checkouts/##; s#-[0-9a-f]{16}/#@#; s#/$##' | sort -u > "$O/b_git.txt"
awk -F'"' '/^name = /{n=$2} /^version = /{v=$2} /^source = "registry/{print n"-"v}' "$L" | sort -u > "$O/lock_registry.txt"
awk -F'"' '/^source = "git/{s=$2; sub(/.*\//,"",s); r=s; sub(/\?.*/,"",s); sub(/.*#/,"",r); print s"@"substr(r,1,7)}' "$L" | sort -u > "$O/lock_git.txt"
echo "registry pairs in the file: $(wc -l < "$O/b_registry.txt") (distinct paths inside .rodata alone: $RO); in lock: $(wc -l < "$O/lock_registry.txt")"
echo "in the file, not in lock: $(comm -23 "$O/b_registry.txt" "$O/lock_registry.txt" | tr '\n' ' ')"
echo "git in the file: $(tr '\n' ' ' < "$O/b_git.txt"); not in lock: $(comm -23 "$O/b_git.txt" "$O/lock_git.txt" | tr '\n' ' ')"
echo "ruint: $(grep -E '^ruint-[0-9]' "$O/b_registry.txt" | tr '\n' ' ')"
rm -f "$O/rodata.bin"
