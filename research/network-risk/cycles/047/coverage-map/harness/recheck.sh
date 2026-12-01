#!/bin/bash
cd /home/user/v4-core/research/network-risk/cycles/047/coverage-map/harness && python3 -I myrun.py ../tree2 ../results/mutants_default.json default run "K003,K007,K024,K025,K032,K050,K051,K055,K056,K057,K058,K059,K061,K063,K064,K066,K067,K068,K069,K070,K083,K089,K091,K093,K095,K104,K107,K108,K109,K124,K128" noiso,iso > /home/user/v4-core/research/network-risk/cycles/047/coverage-map/logs/sweep_default.log 2>&1
echo RECHECK_DONE >> /home/user/v4-core/research/network-risk/cycles/047/coverage-map/logs/pipeline.log
