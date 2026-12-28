"""Block suspected credentials in tool input without reflecting their values."""
import json
import re
import sys

SECRET = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    # A letter before "sk-" means a word (risk-, task-), but \\n, \\r and \\t in the JSON text are line breaks and tabs.
    r"|(?:(?:(?<![A-Za-z])|(?<=\\[nrt]))s[k]-(?:ant-|proj-)?|g[h]p_|github[_]pat_|ya29[.]|y0_|xo[x][a-z]-)[A-Za-z0-9_-]{10,}"
    r"|A[K]IA[0-9A-Z]{16}|A[I]za[0-9A-Za-z_-]{35}"
    r"|\d{6,12}:[A-Za-z0-9_-]{30,}"
)
MESSAGE = "Possible credential. Use a password manager / secret vault. Never paste secrets into files or commands."


def reject_constant(_):
    raise ValueError("Invalid JSON number")


def main():
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        if not raw.strip():
            return 0
        data = json.loads(raw, parse_constant=reject_constant)
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
    except (ValueError, RecursionError):
        print("Invalid JSON input: expected a UTF-8 tool event object.", file=sys.stderr)
        return 2
    call = data.get("toolCall")
    agy = isinstance(call, dict)
    fields = call.get("args") if agy else data.get("tool_input")
    reason = MESSAGE if SECRET.search(json.dumps(fields, ensure_ascii=False)) else None
    if agy:
        output = {"decision": "deny", "reason": reason} if reason else {}
    elif not reason:
        return 0
    elif data.get("hook_event_name") == "PreToolUse":
        output = {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}
    else:
        sys.stderr.reconfigure(encoding="utf-8")
        print(reason, file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
