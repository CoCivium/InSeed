#!/usr/bin/env python3
"""Replace two unverified cryptocurrency destinations in published source files.

Deterministic, idempotent, standard library only. It edits files in place under
the given repository root and prints every file it changed. It never touches .git.

Why: the BTC string is not a valid bech32 address (bech32 forbids b, i, o) and
contains the word "generated"; the ETH address has no verified owner. Neither may
be presented on a public site as a payment destination until its owner is verified.
Reversal: `git revert` of the commit that applied this script.
"""
import sys
from pathlib import Path

LITERALS = {
    "bc1qtibtnxkidrvhwgsgfvcggenerated": "REMOVED_UNVERIFIED_BTC_PLACEHOLDER",
    "0x618a9dafdde73ebe1de12fa3e62012bc05e51cf0": "REMOVED_UNVERIFIED_ETH_DESTINATION",
}
TEXT_SUFFIXES = {".html", ".json", ".ps1", ".md", ".txt", ".csv", ".js", ".yml", ".yaml"}


def main(root: Path) -> int:
    changed = 0
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or not path.is_file() or path.is_symlink():
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if path.name == Path(__file__).name or path.parts[-2:] == ("tests", "test_inseed_candidate_r2.py"):
            continue
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        new = text
        for old, rep in LITERALS.items():
            new = new.replace(old, rep)
        if new != text:
            path.write_bytes(new.encode("utf-8"))
            print(path.relative_to(root).as_posix())
            changed += 1
    print(f"changed_files={changed}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()))
