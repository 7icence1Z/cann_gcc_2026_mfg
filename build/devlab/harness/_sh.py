"""Run a shell snippet on the devlab container. The snippet lives in a local file, so no
PowerShell quoting ever touches it.

Usage:  python -B build/devlab/harness/_sh.py <local_snippet_file> [timeout]
        python -B build/devlab/harness/_sh.py -e              # read snippet from stdin
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
import _devlab  # noqa: E402


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "-e":
        text = sys.stdin.read()
    else:
        text = pathlib.Path(argv[0]).read_text(encoding="utf-8")
    timeout = int(argv[1]) if len(argv) > 1 else 120
    r = _devlab.sh(text, timeout=timeout)
    print(r.get("out", ""))
    if r.get("err"):
        print("--- stderr ---")
        print(str(r.get("err"))[:800])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
