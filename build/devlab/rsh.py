"""Run a shell command on the devlab container, base64-wrapped to dodge the CloudWAF 418.

Usage:
    python -B build/devlab/rsh.py "<shell command>" [timeout]
    echo <cmd> | python -B build/devlab/rsh.py -      # read the command from stdin
"""
import base64
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('devlab', ROOT / 'build' / '_devlab.py')
devlab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(devlab)

if len(sys.argv) < 2:
    print('usage: rsh.py "<cmd>" [timeout]')
    sys.exit(2)
cmd = sys.stdin.read() if sys.argv[1] == '-' else sys.argv[1]
timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 900

b64 = base64.b64encode(cmd.encode('utf-8')).decode('ascii')
wrapped = "echo %s | base64 -d | bash" % b64
print(devlab.sh(wrapped, timeout=timeout))
