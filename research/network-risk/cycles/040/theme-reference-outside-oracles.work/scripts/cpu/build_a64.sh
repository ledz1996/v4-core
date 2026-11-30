#!/bin/sh
# Cross-compile scripts/cpu/routines.c for AArch64 with clang and link it with lld so that calls are resolved; disassemble with llvm-objdump.
# -fno-vectorize -fno-slp-vectorize: the model has no NEON ext instruction, which clang uses when it vectorises the limb loops.
set -e
cd "$(dirname "$0")/../../build/a64"
clang --target=aarch64-linux-gnu -O2 -fno-vectorize -fno-slp-vectorize -ffreestanding -fno-builtin -fno-stack-protector -fvisibility=hidden -fPIC -nostdlib -shared -fuse-ld=lld ../../scripts/cpu/routines.c -o routines-a64.so
llvm-objdump -d --no-show-raw-insn routines-a64.so > routines-a64.dis
sha256sum routines-a64.so > SHA256SUMS; clang --version | head -1 > TOOLCHAIN; llvm-objdump --version | head -2 | tail -1 >> TOOLCHAIN; ld.lld --version >> TOOLCHAIN
