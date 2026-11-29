"""Napodobenina příkazu `claude` pro testy (nic neposílá ven).

Chování řídí soubory ve složce stavu (první argument): response.json (vypíše se na stdout),
stderr.txt + exit kód v exit.txt, sleep.txt (počet sekund čekání). Každé volání zapíše
calls.jsonl.
"""

import json
import os
import sys
import time
from pathlib import Path

# první argument = složka se stavem (předává ho test v cli_prefix), zbytek = argumenty claude
here = Path(sys.argv[1])
args = sys.argv[2:]
prompt = sys.stdin.buffer.read().decode("utf-8")
with (here / "calls.jsonl").open("a", encoding="utf-8") as f:
    f.write(
        json.dumps(
            {
                "argv": args,
                "prompt": prompt,
                "cwd": os.getcwd(),
                "has_token": bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")),
                "env_keys": sorted(os.environ),
            },
            ensure_ascii=False,
        )
        + "\n"
    )
if (here / "sleep.txt").exists():
    time.sleep(float((here / "sleep.txt").read_text()))
if (here / "stderr.txt").exists():
    sys.stderr.write((here / "stderr.txt").read_text(encoding="utf-8"))
if (here / "response.json").exists():
    sys.stdout.buffer.write((here / "response.json").read_bytes())
sys.exit(int((here / "exit.txt").read_text()) if (here / "exit.txt").exists() else 0)
