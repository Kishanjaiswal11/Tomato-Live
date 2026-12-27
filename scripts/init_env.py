"""Initialize a fresh local development configuration without overwriting credentials."""

from pathlib import Path
from secrets import token_hex

root = Path(__file__).resolve().parents[1]
with (root / ".env").open("x", encoding="utf-8") as output:
    for line in (root / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.endswith("="):
            line += token_hex(32)
        print(line, file=output)
