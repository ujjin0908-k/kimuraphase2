# Usage Zero add-ons (from `zero cloud-script`). Runs before Claude starts, so they load from the first message.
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
echo "Usage Zero: installed${installed:- nothing new}${failed:+; failed$failed}"
