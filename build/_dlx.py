# -*- coding: utf-8 -*-
"""Run build/_devlab.py with the local HTTP proxy bypassed.

The Windows box has HTTPS_PROXY=127.0.0.1:7890 set; when that tunnel is down every devlab call
dies with ProxyError. The devlab host is reachable directly, so force NO_PROXY for this host.

Usage (identical to _devlab.py):
    python -X utf8 -B build/_dlx.py ping
    python -X utf8 -B build/_dlx.py run "<cmd>" [timeout]
    python -X utf8 -B build/_dlx.py put <local> <remote>
    python -X utf8 -B build/_dlx.py get <remote> <local>
"""
import os
import runpy
import sys

os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for k in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy'):
    os.environ.pop(k, None)

sys.argv = [r'D:\cann_gcc_2026_mfg\build\_devlab.py'] + sys.argv[1:]
runpy.run_path(r'D:\cann_gcc_2026_mfg\build\_devlab.py', run_name='__main__')
