#!/usr/bin/env bash
# Forward to the maintained app-build CLI; never print credential contents.
set -euo pipefail
builder_dir="${APP_BUILD_DIR:-/home/Projects/tools/app-build}"
runner_cli="$builder_dir/tools/runner-control/src/cli.mjs"
if [[ ! -f "$runner_cli" ]]; then
  echo "Runner CLI missing: $runner_cli. Clone the app-build repository or set APP_BUILD_DIR." >&2
  exit 1
fi
command -v node >/dev/null || { echo 'Node 24 is required.' >&2; exit 1; }
mode="${1:-help}"
if [[ "$mode" == help || "$mode" == refresh ]]; then
  exec node "$runner_cli" "$@"
fi
args=("$@")
key_file=''
explicit_key=false
for ((i=0; i<${#args[@]}; i++)); do
  [[ "${args[i]}" != -- ]] || break
  if [[ "${args[i]}" == --key-file ]]; then
    if (( i+1 >= ${#args[@]} )); then echo 'Missing --key-file value.' >&2; exit 1; fi
    key_file="${args[i+1]}"
    explicit_key=true
    break
  fi
done
auth_args=()
if [[ "$explicit_key" == true ]]; then
  [[ -f "$key_file" && -r "$key_file" && -s "$key_file" ]] || { echo 'Explicit key file is missing, unreadable or empty.' >&2; exit 1; }
elif [[ -z "${RUNNER_KEY:-}" ]]; then
  key_file="${RUNNER_KEY_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/app-build/runner-key}"
  [[ -f "$key_file" && -r "$key_file" && -s "$key_file" ]] || {
    echo 'Configure RUNNER_KEY, --key-file, or RUNNER_KEY_FILE before starting/controlling a session. No workflow was dispatched.' >&2
    exit 1
  }
  auth_args=(--key-file "$key_file")
fi
exec node "$runner_cli" "${auth_args[@]}" "$@"
