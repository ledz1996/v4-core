#!/bin/bash
# Usage: run_tree.sh <tree>   whole suite with --isolate, then without
cd "$(dirname "$0")"
./run_suite.sh $1 isolate
./run_suite.sh $1 shared
echo done > logs/$1.done
