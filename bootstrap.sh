#!/usr/bin/env bash
# The first commands on a new box, after Ubuntu Server is installed, you can
# log in, and the deploy key is in place (README.md, "done by hand").
set -euo pipefail
sudo apt-get update
sudo apt-get install -y git ansible
cd "$(dirname "$0")"
./apply.sh
echo "Now join Tailscale if this box has not: sudo tailscale up"
