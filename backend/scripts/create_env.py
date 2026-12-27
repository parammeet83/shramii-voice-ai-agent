"""Create .env from .env.example with random database passwords. Never overwrites an existing .env.

Uses only the standard library, so it runs before anything is installed.
"""

import re
import secrets
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    target = REPO_ROOT / ".env"
    if target.exists():
        print(f"{target} already exists, left unchanged")
        return
    template = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    # Hexadecimal passwords need no escaping inside MONGODB_URI.
    content = re.sub(
        r"^(POSTGRES_PASSWORD|MONGO_PASSWORD)=$",
        lambda match: f"{match[1]}={secrets.token_hex(16)}",
        template,
        flags=re.MULTILINE,
    )
    target.write_text(content, encoding="utf-8", newline="\n")
    print(f"Created {target} with random database passwords")


if __name__ == "__main__":
    main()
