#!/usr/bin/env bash
# Review gate for nm-portal.
#
#   review-gate.sh check              Run by Claude Code before every shell command
#                                     (see .claude/settings.json). Refuses a
#                                     "git commit" unless the staged change is the
#                                     one nm-reviewer approved.
#   review-gate.sh fingerprint        Prints the fingerprint of the staged change.
#   review-gate.sh approve <print>    Run by the nm-reviewer agent, and only by it,
#                                     when its verdict is APPROVE. Records the
#                                     fingerprint it was given, provided the staged
#                                     change still has that fingerprint.
#
# The approval is kept in .claude/review-approved (git-ignored).
#
# What "check" insists on before a commit:
#   1. It comes from the Bash tool, the command starts with the two words
#      "git commit" with nothing between or before them, there is no second
#      commit, and the command holds no $( ), backtick, <( ) or >( ) that could
#      run something else first. Otherwise the index could change after this check
#      has looked at it. What follows the commit in the same call is not checked.
#   2. No tracked file has unstaged changes. Then "git commit -a" or
#      "git commit <path>" cannot commit anything that is not already staged.
#   3. The staged change has the approved fingerprint. With nothing staged, only
#      "--amend" (a message-only amend) is let through.
#
# Not covered, by design:
#   - other commands that create commits: merge, rebase, cherry-pick, revert, am,
#     commit-tree with update-ref;
#   - a git alias for commit, or a git pre-commit hook, that is already configured;
#   - a commit hidden from the text of the command: built from variables, run
#     through eval, or sitting inside a script file;
#   - "git commit <path>" with a clean tree, which commits part of what was
#     approved (never anything that was not);
#   - commits typed by hand outside Claude Code;
#   - a failure of this script itself, which does not block the command.
set -u

# "check" starts in the project folder, where the JSON readers are; "fingerprint"
# and "approve" work on the repository the caller is standing in.
if [ "${1:-check}" = check ]; then
  root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
  cd "$root" 2>/dev/null || exit 0
else
  root="$(git rev-parse --show-toplevel 2>/dev/null)" || root="${CLAUDE_PROJECT_DIR:-}"
  # Outside a repository there is no staged change to fingerprint or approve.
  if [ -z "$root" ] || ! cd "$root" 2>/dev/null || ! git rev-parse --git-dir >/dev/null 2>&1; then
    echo "Review gate: not inside a git repository." >&2
    exit 1
  fi
fi
marker=".claude/review-approved"

staged_id() {
  git diff --cached --binary | git hash-object --stdin
}

refuse() {
  echo "Review gate: $1" >&2
  exit 2
}

# read_field <json> <key>...   Prints one string from the hook's JSON input.
# Fails (non-zero) when there is no JSON reader or the reader could not read the
# input; the caller then refuses anything that could be a commit. The Python
# reader works on bytes, so a message in Japanese or Burmese cannot trip it up.
read_field() {
  local json="$1" py
  shift
  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$json" | jq -r 'getpath($ARGS.positional) // empty' --args "$@" 2>/dev/null
    return $?
  fi
  for py in .venv/Scripts/python.exe .venv/bin/python; do
    if [ -x "$py" ]; then
      printf '%s' "$json" | "$py" -I -c '
import json, sys
value = json.loads(sys.stdin.buffer.read())
for key in sys.argv[1:]:
    value = (value or {}).get(key)
sys.stdout.buffer.write((value or "").encode("utf-8"))' "$@" 2>/dev/null
      return $?
    fi
  done
  return 1
}

# Detection is loose on purpose: with quotes removed, the word "git" followed in
# the same simple command by the word "commit". It also catches harmless
# commands such as "git log --grep commit", which are then refused below.
commit_anywhere='(^|[^[:alnum:]_.-])git(\.exe)?[[:space:]]([^;&|]*[[:space:]])?commit([^[:alnum:]_.=-]|$)'
# The only form let through: the command starts with exactly these two words.
commit_alone='^[[:space:]]*git[[:space:]]+commit([[:space:]]|$)'
alias_option='(^|[^[:alnum:]_.-])git(\.exe)?[[:space:]][^;&|]*alias\.'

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
    if ! command_text="$(read_field "$input" tool_input command)"; then
      # The JSON could not be read: refuse anything that could be a commit.
      if printf '%s' "$input" | grep -Eiq 'git.*commit'; then
        refuse "cannot read this command (jq or the project's Python is missing, or failed), and it may be a commit. Install jq or create the virtual environment, then try again."
      fi
      exit 0
    fi
    tool_name="$(read_field "$input" tool_name)"
    tool_name="${tool_name//$'\r'/}"
    shell_dir="$(read_field "$input" cwd)"
    shell_dir="${shell_dir//$'\r'/}"
    command_text="${command_text//$'\r'/}"
    first_line="${command_text%%$'\n'*}"

    # A copy for detection only: continued lines joined the way the shell joins
    # them, quotes removed, one line, separators set apart.
    flat="${command_text//$'\\\n'/}"
    flat="${flat//$'`\n'/ }"
    flat="${flat//$'\n'/ ; }"
    flat="${flat//\"/}"
    flat="${flat//\'/}"
    flat="${flat//;/ ; }"
    flat="${flat//&/ & }"
    flat="${flat//|/ | }"

    if printf '%s\n' "$flat" | grep -Eiq "$alias_option"; then
      refuse "a git alias set in this command could stand in for a commit. Run the git command without \"alias.\"."
    fi

    # Only "git commit" is gated. Everything else passes straight through.
    if ! printf '%s\n' "$flat" | grep -Eiq "$commit_anywhere"; then
      exit 0
    fi

    mention="If this command only mentions a commit in some text (a message, a search, a document), put that text in a file and pass the file instead."

    if [ "$tool_name" != "Bash" ]; then
      refuse "commit from the Bash tool, not from ${tool_name:-this tool}. $mention"
    fi

    if ! printf '%s\n' "$first_line" | grep -Eq "$commit_alone"; then
      refuse "run the commit as a command of its own, starting with \"git commit\" (nothing before it and nothing between the two words). Stage the files and have nm-reviewer review them in earlier steps. $mention"
    fi

    # One commit per call: a second one would ride on the first one's approval.
    if [ "$(printf '%s\n' "$flat" | grep -Eio "$commit_anywhere" | wc -l)" -gt 1 ]; then
      refuse "only one commit per command. Each commit needs its own review of what is staged for it. If the message itself mentions one, pass it from a file with -F."
    fi

    # Nothing in the command may run before the commit does.
    case "$command_text" in
      *'$('*|*'`'*|*'<('*|*'>('*)
        refuse "a commit command may not contain \$( ), backticks, <( ) or >( ), because they run before the commit and could stage something. Write the message to a file and pass it with -F, or use plain -m."
        ;;
    esac

    # Judge the repository the shell is in, which may be another worktree.
    if [ -n "$shell_dir" ] && top="$(git -C "$shell_dir" rev-parse --show-toplevel 2>/dev/null)"; then
      cd "$top" 2>/dev/null || refuse "cannot enter the repository this commit would run in."
    fi

    if ! git diff --quiet; then
      refuse "tracked files have changes that are not staged. Stage them and have nm-reviewer review them, or set them aside (git stash --keep-index), before committing."
    fi

    if git diff --cached --quiet; then
      if printf '%s\n' "$first_line" | grep -Eq -- '[[:space:]]--amend([[:space:]]|$)'; then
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
