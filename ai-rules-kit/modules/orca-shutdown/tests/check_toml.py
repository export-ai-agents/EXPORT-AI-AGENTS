"""Проверка config.toml: разбирается ли файл и выключена ли телеметрия Codex.
Запуск: python -I check_toml.py <путь> [expect_off|expect_default]
Печатает OK/FAIL и выходит с кодом 0/1."""
import sys
try:
    import tomllib
except ImportError:
    print("FAIL не проверено: нужен Python 3.11 или новее")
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
