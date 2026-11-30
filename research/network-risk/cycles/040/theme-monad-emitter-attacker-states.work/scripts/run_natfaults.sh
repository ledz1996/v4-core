#!/bin/bash
# planted faults on the expectation side of the native end-to-end runs, 1,000 scenarios each, seed 6900
cd "$(dirname "$0")/.."
python3 -I scripts/nat40.py siteB 1000 6900 wide-high-limb-dropped > out/native/natfault-1.log 2>&1
python3 -I scripts/nat40.py siteB 1000 6900 q96-as-q95 > out/native/natfault-2.log 2>&1
python3 -I scripts/nat40.py siteB 1000 6900 rounding-inverted > out/native/natfault-3.log 2>&1
python3 -I scripts/nat40.py donate 1000 6900 feegrowth-quotient-128-bits > out/native/natfault-4.log 2>&1
python3 -I scripts/nat40.py exout 1000 6900 exact-output-fee-rounded-down > out/native/natfault-5.log 2>&1
