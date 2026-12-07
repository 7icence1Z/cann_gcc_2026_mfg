# -*- coding: utf-8 -*-
import importlib.util
import io
import sys

HERE = 'build'
sp = importlib.util.spec_from_file_location('v2195_verify', HERE + '/v2195_verify.py')
m = importlib.util.module_from_spec(sp)
sp.loader.exec_module(m)

kern = io.open(m.ppath(m.PKG, m.KERN), encoding='utf-8', newline='').read()
print('kernel len', len(kern))
try:
    k2 = m.my_hooks(kern)
    print('my_hooks ok, len', len(k2))
except SystemExit as e:
    s = str(e)
    print('SYSTEMEXIT in my_hooks len=%d' % len(s))
    print(s[-1200:])
    sys.exit(1)
try:
    ex = m.VM.compose(k2, 'dbg', True)
    print('compose new ok:', ex)
except SystemExit as e:
    s = str(e)
    print('SYSTEMEXIT in compose len=%d' % len(s))
    print(s[:800])
    sys.exit(1)
