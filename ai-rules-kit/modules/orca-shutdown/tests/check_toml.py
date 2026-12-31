"""Checks config.toml: can the file be read and is the telemetry of Codex off Codex.
Start: python -I check_toml.py <path> [expect_off|expect_default]
Prints OK/FAIL and goes out with the code 0/1."""
import sys
try:
    import tomllib
except ImportError:
    print("FAIL not checked: Python 3.11 or newer is needed")
    sys.exit(1)

path, mode = sys.argv[1], sys.argv[2]
with open(path, "rb") as fh:
    data = tomllib.load(fh)
analytics = data.get("analytics", {}).get("enabled")
feedback = data.get("feedback", {}).get("enabled")
if mode == "expect_off":
    ok = analytics is False and feedback is False
else:
    ok = "analytics" not in data and "feedback" not in data
print(("OK" if ok else "FAIL") + f" analytics={analytics} feedback={feedback} tables={len(data)}")
sys.exit(0 if ok else 1)
