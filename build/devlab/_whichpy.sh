#!/bin/bash
echo "which python3:"; command -v python3 || echo "(none)"
echo "which python :"; command -v python || echo "(none)"
echo "which python.exe:"; command -v python.exe || echo "(none)"
echo "--- pipe test ---"
printf '1.0\n2.0\n3.0\n' > /tmp/_pv.txt
python3 -c "import sys; v=[float(x) for x in sys.stdin.read().split()]; print('py3 ok', len(v))" < /tmp/_pv.txt || echo "python3 failed rc=$?"
python -c "import sys; v=[float(x) for x in sys.stdin.read().split()]; print('py ok', len(v))" < /tmp/_pv.txt || echo "python failed rc=$?"
