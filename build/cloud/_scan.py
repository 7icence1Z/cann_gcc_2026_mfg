"""Pre-push hygiene: scan everything that is about to be committed for secrets.

Reads the cloud password out of .secret/cloud_910b.txt (never printed) and greps
every staged file for it plus the usual credential shapes.
"""
import pathlib
import re
import subprocess
import sys

MARKERS = ["eyJ1c", "gho_", "ghp_", "auth.txt", "Cookie:", "cookie:", "Authorization:"]

secret = pathlib.Path(".secret/cloud_910b.txt")
needles = list(MARKERS)
if secret.exists():
    for line in secret.read_text(encoding="utf-8", errors="ignore").splitlines():
        key, _, value = line.partition("=")
        if key.strip().lower() not in {"password", "pass", "pwd", "token"}:
            continue
        value = value.strip().strip('"').strip("'")
        if len(value) >= 6:
            needles.append(value)
    if not any(len(n) >= 6 for n in needles if n not in MARKERS):
        print("WARN: no password line found in .secret/cloud_910b.txt")
else:
    print("WARN: .secret/cloud_910b.txt missing, cannot test the password needle")

needles = [n for n in needles if n]
staged = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"],
                        capture_output=True, check=True).stdout.decode().split("\0")
staged = [s for s in staged if s]

hits = 0
big = []
for rel in staged:
    p = pathlib.Path(rel)
    if not p.is_file():
        continue
    raw = p.read_bytes()
    if len(raw) > 40 * 1024 * 1024:
        big.append((rel, len(raw)))
    text = raw.decode("utf-8", errors="ignore")
    for needle in needles:
        if needle in text:
            if needle in MARKERS and rel == "AGENTS.md":
                continue  # the discipline text names the markers on purpose
            label = "<cloud password>" if needle not in MARKERS else needle
            print(f"SECRET HIT {label} in {rel} ({text.count(needle)}x)")
            hits += 1
    ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t\r"]
    if ctrl and p.suffix in {".md", ".py", ".sh", ".cpp", ".h", ".tsv", ".txt"}:
        print(f"CTRL-CHAR {rel}: {[hex(ord(c)) for c in ctrl[:4]]}")

print(f"staged files: {len(staged)}")
print(f"secret hits: {hits}")
print(f"files over 40 MiB: {big if big else 'none'}")
sys.exit(1 if hits or big else 0)
