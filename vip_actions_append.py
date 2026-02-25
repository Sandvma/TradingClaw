import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(__file__)
PATH = os.path.join(ROOT, "logs", "vip_actions.jsonl")


def utc_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv):
    # Supports either:
    # 1) inline JSON string argument, or
    # 2) file path argument like @C:\path\to\payload.json
    if len(argv) < 2:
        print("Usage: python vip_actions_append.py '<json>' | @payload.json")
        return 2

    arg = argv[1]
    if arg.startswith("@"):  # read JSON from file
        p = arg[1:]
        with open(p, "r", encoding="utf-8") as f:
            raw = f.read()
    else:
        raw = arg

    obj = json.loads(raw)
    obj.setdefault("ts", utc_iso())

    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    print(f"APPENDED {PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
