#!/bin/bash
# Step 1: unmodified src, model 0 (plain EVM), protocol fees off and on, with and without --isolate, several seeds
d=$(dirname "$0")
$d/campaign.sh s1_m0_pf1_0x45_noiso 0 1 0x45 2000 60
$d/campaign.sh s1_m0_pf1_0x45_iso   0 1 0x45 1000 60 --isolate
$d/campaign.sh s1_m0_pf0_0x45_noiso 0 0 0x45 1000 60
for s in 0x1 0x2024 0xbeef 0xc0ffee; do
  $d/campaign.sh s1_m0_pf1_${s}_noiso 0 1 $s 1000 60
done
$d/campaign.sh s1_m0_pf1_0x1_iso 0 1 0x1 500 60 --isolate
