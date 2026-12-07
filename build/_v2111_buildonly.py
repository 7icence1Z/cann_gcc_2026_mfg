# -*- coding: utf-8 -*-
"""只编不跑：先抓语法/桩兼容错误，再写正式验证脚本。"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2111_verify'))
from harness import H
h = H()
print('BUILD OK', h.exe)
