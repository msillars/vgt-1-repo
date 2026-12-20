#!/usr/bin/env bash
# Makes the server match host/playbook.yml.  ./apply.sh --check changes nothing.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v ansible-playbook >/dev/null; then
  echo "Ansible is not installed. Run: sudo apt-get install -y ansible"; exit 1
fi
extra=()
[ "${1:-}" = "--check" ] && extra=(--check --diff)
ansible-playbook -i localhost, -c local --ask-become-pass "${extra[@]}" host/playbook.yml
