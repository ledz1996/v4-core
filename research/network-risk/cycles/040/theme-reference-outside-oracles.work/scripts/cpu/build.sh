#!/bin/sh
# Compile scripts/cpu/routines.c and scan.c into build/cpu/*.so and disassemble each with objdump (Intel syntax).
# clang gets -fno-builtin so that zeroing loops stay loops instead of calls to memset through the PLT, which the model cannot follow.
# -fno-tree-loop-distribute-patterns keeps gcc from turning the zeroing loops into rep stos, which the model does not have.
set -e
cd "$(dirname "$0")/../../build/cpu"
SRC=../../scripts/cpu
COMMON="-shared -fPIC -fvisibility=hidden -fno-stack-protector"
b() { name=$1; shift; "$@" $COMMON -o $name.so $SRC/routines.c; objdump -d -M intel --no-show-raw-insn $name.so > $name.dis; }
b gcc-O2 gcc -O2 -fno-tree-loop-distribute-patterns
b gcc-O2-bmi gcc -O2 -fno-tree-loop-distribute-patterns -mbmi -mbmi2 -mlzcnt -madx
b gcc-O1 gcc -O1 -fno-tree-loop-distribute-patterns
b gcc-O0 gcc -O0
b clang-O2 clang -O2 -fno-builtin
b clang-O2-bmi clang -O2 -fno-builtin -mbmi -mbmi2 -mlzcnt -madx
b gcc-O2-norot gcc -O2 -fno-tree-loop-distribute-patterns -DNO_ROTATE_IDIOM
b clang-O2-norot clang -O2 -fno-builtin -DNO_ROTATE_IDIOM
b gcc-O0-norot gcc -O0 -DNO_ROTATE_IDIOM
b gcc-O1-norot gcc -O1 -fno-tree-loop-distribute-patterns -DNO_ROTATE_IDIOM
b gcc-O2-default gcc -O2
s() { name=$1; shift; "$@" $COMMON -fno-tree-vectorize -o $name.so $SRC/scan.c; objdump -d -M intel --no-show-raw-insn $name.so > $name.dis; }
s scan-gcc-sse2 gcc -O2 -fno-tree-loop-distribute-patterns
s scan-gcc-avx2 gcc -O2 -fno-tree-loop-distribute-patterns -mavx2 -mno-popcnt
s scan-clang-sse2 clang -O2 -fno-builtin
s scan-clang-avx2 clang -O2 -fno-builtin -mavx2 -mno-popcnt
sha256sum *.so > SHA256SUMS
gcc --version | head -1 > TOOLCHAIN; clang --version | head -1 >> TOOLCHAIN; objdump --version | head -1 >> TOOLCHAIN
