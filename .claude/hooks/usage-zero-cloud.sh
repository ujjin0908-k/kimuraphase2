#!/bin/bash
# Written by Usage Zero (/usage-zero:setup rewrites it). Installs this project's add-ons in Claude Code cloud sessions.
set -uo pipefail
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
command -v claude >/dev/null 2>&1 || exit 0
installed=""; failed=""
have="$(claude plugin list --json 2>/dev/null | grep -o '"id": *"[^"]*"' | sed 's/.*"\([^"]*\)"$/\1/' || true)"
if ! grep -qxF usage-zero@usage-zero <<<"$have"; then
  claude plugin marketplace add ujjin0908-k/Zero-Usage >/dev/null 2>&1 || true  # "already added" is fine
  if claude plugin install usage-zero@usage-zero --scope user >/dev/null 2>&1; then installed+=" usage-zero@usage-zero"; else failed+=" usage-zero@usage-zero"; fi
fi
if ! grep -qxF ponytail@ponytail <<<"$have"; then
  claude plugin marketplace add DietrichGebert/ponytail >/dev/null 2>&1 || true  # "already added" is fine
  if claude plugin install ponytail@ponytail --scope user >/dev/null 2>&1; then installed+=" ponytail@ponytail"; else failed+=" ponytail@ponytail"; fi
fi
if ! command -v graphify >/dev/null 2>&1; then
  if { pip install graphifyy && graphify install; } >/dev/null 2>&1; then installed+=" graphify"; else failed+=" graphify"; fi
fi
[ -z "$installed$failed" ] && exit 0
msg="Usage Zero:"
[ -n "$installed" ] && msg+=" installed$installed in this cloud session. Plugins turn on after /reload-plugins (or in the next session)."
[ -n "$failed" ] && msg+=" Could not install$failed (blocked network or marketplace?)."
msg+=" To have them on from the first message, run \`/usage-zero:cloud\` for a setup script."
printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s Tell the user this once, in one line."}}\n' "$msg" "$msg"
