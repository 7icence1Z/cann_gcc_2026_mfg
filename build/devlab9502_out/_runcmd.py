"""Run a remote command whose text lives in a file (avoids PowerShell quoting hell).

usage: python -X utf8 -B build/devlab9502_out/_runcmd.py <cmdfile> [timeout]
"""
import importlib.util
import pathlib
import sys

spec = importlib.util.spec_from_file_location("dl", "build/devlab9502.py")
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)

cmd = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").strip()
timeout = sys.argv[2] if len(sys.argv) > 2 else "300"
sys.exit(dl.main(["run", cmd, timeout]) or 0)
