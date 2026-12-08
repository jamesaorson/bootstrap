#!/usr/bin/env bash
# SessionStart hook: inject AI writing tropes guide into the conversation trajectory.
set -euo pipefail

TROPES="$HOME/.gemini/antigravity-cli/tropes.md"
if [[ ! -f "$TROPES" ]]; then
    echo '{}'
    exit 0
fi

jq -Rs '{injectSteps: [{systemMessage: {systemMessage: .}}]}' "$TROPES"
