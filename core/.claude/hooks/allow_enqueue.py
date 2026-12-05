"""PreToolUse hook: allow a few pinned `python3 -I .baseline/baseline.py` commands and nothing else.

Auto mode drops an allow rule for these commands (an interpreter with a flag), and a rule cannot see which
code it runs. This hook answers "allow" only when the copy has the sha256 given in `--sha256`, which lives
in `.claude/settings.json`, a path Claude Code does not let an agent change without a prompt or the auto
mode classifier. Git refs are not trusted: an agent can move them. Otherwise the hook prints nothing and
the call goes through the normal permission flow. Deny rules still win.

Allowed: `enqueue <PR number> <40-hex SHA>` exactly, and the read, check or PR comment commands in READ with
plain words only. A command with any character outside SAFE (so no `;`, `&`, `|`, `<`, `>`, `$`, backtick,
backslash, glob or newline), an option outside OPTIONS (no abbreviations) or `--file` with any value but
`-` gets nothing: `review-report --file <path>` could post a local file.

On allow it also sets `hookSpecificOutput.additionalContext`, so the session can see that the hook ran:
`permissionDecisionReason` goes to the debug log only for "allow", while additionalContext is "added to Claude's
context alongside the tool result" (PreToolUse decision control table).
https://code.claude.com/docs/en/hooks#pretooluse-decision-control (checked 2026-12-05)
"""
import hashlib
import json
import os
import re
import shlex
import sys

PREFIX = "python3 -I .baseline/baseline.py "
ENQUEUE = re.compile(re.escape(PREFIX) + r"enqueue [1-9][0-9]{0,9} [0-9a-f]{40}")
# Never `run` or `doctor`: they execute what `.baseline/commands.json` or `.mise.toml` names, which is not pinned.
READ = {"review-preflight", "review-status", "review-report", "cross-review", "bot-review", "check", "budget"}
OPTIONS = {"--remote", "--json", "--file", "--thread", "--exception", "--app", "--effort", "--implementer", "--why",
           "--dry-run"}
# Words, spaces, quotes, URL punctuation and Korean prose marks: bash, zsh and shlex split these the same way.
SAFE = re.compile(r"[\w '\".,:/=@+%\-·「」—…]*")


def subcommand(command):
    """The subcommand when the command may be allowed, else None."""
    if ENQUEUE.fullmatch(command):
        return "enqueue"
    if not command.startswith(PREFIX) or not SAFE.fullmatch(command):
        return None
    words = shlex.split(command)
    if len(words) < 4 or words[3] not in READ:
        return None
    for i, word in enumerate(words[4:], 4):
        if word.startswith("=") or (word.startswith("-") and word not in OPTIONS and words[i - 1] != "--file"):
            return None  # zsh expands a leading "="
        if word == "--file" and words[i + 1:i + 2] != ["-"]:
            return None
    return words[3]


def allowed(event, want):
    if event.get("tool_name") != "Bash":
        return None
    name = subcommand(event["tool_input"]["command"])
    if name is None:
        return None
    folder = os.path.join(event["cwd"], ".baseline")
    copy = os.path.join(folder, "baseline.py")
    if os.path.islink(folder) or os.path.islink(copy):
        return None
    with open(copy, "rb") as f:
        return name if hashlib.sha256(f.read()).hexdigest() == want else None


def main(argv):
    try:
        if len(argv) != 2 or argv[0] != "--sha256" or not re.fullmatch(r"[0-9a-f]{64}", argv[1]):
            return 0
        name = allowed(json.load(sys.stdin), argv[1])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        name = None
    if name:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow",
            "permissionDecisionReason": f"baseline {name} (pinned copy)",
            "additionalContext": f"baseline {name} 훅이 고정된 baseline.py(sha256 {argv[1][:12]})로 허용했다"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
