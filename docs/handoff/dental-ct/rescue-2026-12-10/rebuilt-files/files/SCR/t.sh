set -Eeuo pipefail
f() { echo $$ > pid; trap 'rm -f pid; echo exit-trap-ran >> out' EXIT; trap 'echo err' ERR; sleep 30; echo after; }
f
