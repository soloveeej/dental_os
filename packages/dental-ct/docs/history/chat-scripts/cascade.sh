#!/bin/bash
# Rebase the later stage branches onto the earlier ones after a change lower in the chain.
# usage: cascade.sh <old stage2 tip> <old stage3 tip> <old stage5 tip>   (the tips each later branch was built on)
set -e
O2=$1; O3=$2; O5=$3
cd /home/claude/wt_s3 && git rebase --onto wip/dental-ct-stage2 "$O2" >/dev/null && echo "stage3 -> $(git rev-parse --short HEAD)"
cd /home/claude/wt_s5 && git rebase --onto wip/dental-ct-stage3 "$O3" >/dev/null && echo "stage5 -> $(git rev-parse --short HEAD)"
cd /home/claude/wt_s6 && git rebase --onto wip/dental-ct-stage5 "$O5" >/dev/null && echo "stage6 -> $(git rev-parse --short HEAD)"
