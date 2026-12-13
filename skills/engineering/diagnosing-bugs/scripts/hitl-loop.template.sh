#!/usr/bin/env bash
# Human-in-the-loop reproduction loop.
# Copy this file, edit the steps below, and run it.
# The agent runs the script; the user follows prompts in their terminal.
#
# Usage:
#   bash hitl-loop.template.sh
#
# Exit: 0 normal, 1 target symptom observed, 2 unknown or setup/input failure.
# Keep the verdict below in sync with the observation when adapting this script.
# Two helpers:
#   step "<instruction>"          → show instruction, wait for Enter
#   capture VAR "<question>"      → show question, read response into VAR
#
# At the end, captured values are printed as KEY=VALUE for the agent to parse.
#
# `capture` prints its value back to the terminal, where the agent reads it — so
# capture observations, and leave signing in to the user as a `step`.

set -eEuo pipefail
trap 'exit 2' ERR

step() {
  printf '\n>>> %s\n' "$1"
  read -r -p "    [Enter when done] " _
}

capture() {
  local var="$1" question="$2" answer
  printf '\n>>> %s\n' "$question"
  read -r -p "    > " answer
  printf -v "$var" '%s' "$answer"
}

# --- edit below ---------------------------------------------------------

step "Open the app at http://localhost:3000 and sign in."

capture ERRORED "Click 'Export'. Target error (y), normal export (n), or unsure/setup failed (?)?"
case "$ERRORED" in
  y|Y|yes|YES) verdict=1 ;;
  n|N|no|NO)   verdict=0 ;;
  *) printf 'Unknown observation or setup failure.\n' >&2; exit 2 ;;
esac

capture ERROR_MSG "Paste the redacted error message (or 'none'):"

# --- edit above ---------------------------------------------------------

printf '\n--- Captured ---\n'
printf 'ERRORED=%s\n' "$ERRORED"
printf 'ERROR_MSG=%s\n' "$ERROR_MSG"
exit "$verdict"
