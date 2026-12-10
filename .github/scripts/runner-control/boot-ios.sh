#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$SESSION_STATE_DIR"
xcrun simctl list devices available --json > "$SESSION_STATE_DIR/simulators.json"
simulator_sdk=$(xcrun --sdk iphonesimulator --show-sdk-version)
sim=$(node "$(dirname "$0")/select-ios-simulator.mjs" "$SESSION_STATE_DIR/simulators.json" "$simulator_sdk")
echo "$sim" > "$SESSION_STATE_DIR/simulator-id"
xcrun simctl boot "$sim"
xcrun simctl bootstatus "$sim" -b
