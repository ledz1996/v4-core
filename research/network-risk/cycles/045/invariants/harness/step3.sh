#!/bin/bash
# Step 3: environment models on unmodified src. sharedTx/bundle handlers model shared transient storage (g).
d=$(dirname "$0")
for m in 1 2 3 4 5 6 7; do
  $d/campaign.sh s3_m${m}_pf1_0x45_noiso $m 1 0x45 600 60
  $d/campaign.sh s3_m${m}_pf0_0xbeef_noiso $m 0 0xbeef 400 60
done
for m in 1 2 6; do
  $d/campaign.sh s3_m${m}_pf1_0x7_iso $m 1 0x7 200 60 --isolate
done
