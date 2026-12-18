#!/usr/bin/env bash
# Review gate for nm-portal.
#
#   review-gate.sh check              Run by Claude Code before every shell command
#                                     (see .claude/settings.json). Refuses a
#                                     "git commit" unless it commits exactly the
#                                     staged change nm-reviewer approved.
#   review-gate.sh fingerprint        Prints the fingerprint of the staged change.
#   review-gate.sh approve <print>    Run by the nm-reviewer agent, and only by it,
#                                     when its verdict is APPROVE. Records the
#                                     fingerprint it was given, provided the staged
#                                     change still has that fingerprint.
#
# The approval is kept in .claude/review-approved (git-ignored).
#
# What "check" insists on before a commit:
#   1. The commit runs on its own: nothing before it in the same call except "cd",
#      and no second commit after it. Otherwise something could change the index
#      after this check has looked at it.
#   2. No tracked file has unstaged changes. Then "git commit -a" or
#      "git commit <path>" cannot commit anything that is not already staged.
#   3. The staged change has the approved fingerprint. With nothing staged, only
#      "--amend" (a message-only amend) is let through.
#
# Not covered, by design: other commands that create commits (merge, rebase,
# cherry-pick, revert, am), commits typed by hand outside Claude Code, and a
# failure of this script itself, which does not block the command.
set -u

root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
cd "$root" 2>/dev/null || exit 0
marker=".claude/review-approved"

staged_id() {
  git diff --cached --binary | git hash-object --stdin
}

refuse() {
  echo "Review gate: $1" >&2
  exit 2
}

# Prints the shell command held in the hook's JSON input. Fails (non-zero) when
# there is no JSON reader or the reader could not read the input; the caller then
# refuses anything that could be a commit. The Python reader works on bytes, so a
# commit message in Japanese or Burmese cannot trip it up on Windows.
read_command() {
  local py
  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$1" | jq -r '.tool_input.command // empty' 2>/dev/null
    return $?
  fi
  for py in .venv/Scripts/python.exe .venv/bin/python; do
    if [ -x "$py" ]; then
      printf '%s' "$1" | "$py" -I -c 'import json,sys; d=json.loads(sys.stdin.buffer.read()); sys.stdout.buffer.write(((d.get("tool_input") or {}).get("command") or "").encode("utf-8"))' 2>/dev/null
      return $?
    fi
  done
  return 1
}

# "git", then any options, then the word "commit", anywhere in the text.
commit_anywhere='(^|[^[:alnum:]_-])git(\.exe)?["'"'"']?([[:space:]]+-[^[:space:]]+([[:space:]]+[^-[:space:]][^[:space:]]*)?)*[[:space:]]+commit([^[:alnum:]_-]|$)'
# The only form let through: optional "cd <dir> &&" (or ";"), then git commit.
commit_alone='^[[:space:]]*(cd[[:space:]]+[^;&|]+(&&|;)[[:space:]]*)?git([[:space:]]+-c[[:space:]]+[^[:space:]]+)*[[:space:]]+commit([[:space:]]|$)'

case "${1:-check}" in
  fingerprint)
    if git diff --cached --quiet; then
      echo "Review gate: nothing is staged." >&2
      exit 1
    fi
    staged_id
    ;;

  approve)
    expected="${2:-}"
    if [ -z "$expected" ]; then
      echo "usage: review-gate.sh approve <fingerprint from 'review-gate.sh fingerprint'>" >&2
      exit 1
    fi
    if git diff --cached --quiet; then
      echo "Review gate: nothing is staged, so there is nothing to approve." >&2
      exit 1
    fi
    if [ "$(staged_id)" != "$expected" ]; then
      echo "Review gate: the staged change is no longer the one that was reviewed. Nothing recorded; review it again." >&2
      exit 1
    fi
    printf '%s\n' "$expected" > "$marker"
    echo "Review gate: approval recorded for staged change $expected."
    ;;

  check)
    input="$(cat)"
    if ! command_text="$(read_command "$input")"; then
      # The JSON could not be read: refuse anything that could be a commit.
      if printf '%s' "$input" | grep -Eq 'git.*commit'; then
        refuse "cannot read this command (jq or the project's Python is missing, or failed), and it may be a commit. Install jq or create the virtual environment, then try again."
      fi
      exit 0
    fi

    # Only "git commit" is gated. Everything else passes straight through.
    if ! printf '%s\n' "$command_text" | grep -Eq "$commit_anywhere"; then
      exit 0
    fi

    if ! printf '%s\n' "$command_text" | head -n 1 | grep -Eq "$commit_alone"; then
      refuse "run the commit as a command of its own, written as \"git commit ...\" (only \"cd <dir> &&\" may come before it, and the only option allowed between git and commit is -c key=value). Stage the files and have nm-reviewer review them in earlier steps. If this command only mentions a commit in some text, put that text in a file instead."
    fi

    # One commit per call: a second one would ride on the first one's approval.
    if [ "$(printf '%s\n' "$command_text" | grep -Eo "$commit_anywhere" | wc -l)" -gt 1 ]; then
      refuse "only one commit per command. Each commit needs its own review of what is staged for it. If the message itself mentions a commit, pass it from a file with -F."
    fi

    if ! git diff --quiet; then
      refuse "tracked files have changes that are not staged. Stage them and have nm-reviewer review them, or set them aside (git stash --keep-index), before committing."
    fi

    if git diff --cached --quiet; then
      if printf '%s\n' "$command_text" | head -n 1 | grep -Eq -- '[[:space:]]--amend([[:space:]]|$)'; then
        exit 0
      fi
      refuse "nothing is staged. Stage the files by name, have nm-reviewer review the staged change, then commit."
    fi

    if [ -f "$marker" ] && [ "$(cat "$marker")" = "$(staged_id)" ]; then
      exit 0
    fi

    refuse "this staged change has not been approved by nm-reviewer. Run the nm-reviewer agent on the staged change, fix its blockers, and commit once its verdict is APPROVE. Staging anything after an approval cancels it. Do not record an approval yourself."
    ;;

  *)
    echo "usage: review-gate.sh check | fingerprint | approve <fingerprint>" >&2
    exit 1
    ;;
esac
