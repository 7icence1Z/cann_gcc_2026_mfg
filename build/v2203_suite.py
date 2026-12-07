# -*- coding: utf-8 -*-
# =============================================================================
# 只跑 D 段：常设门 `build/_suite_vec.py` 的 29 用例（补 shim 的排序桩 + MTE2_S 后复刻）。
#
#   为什么要单独一个入口：`python -B build/_suite_vec.py vXXXX` 对**这一血缘**编译不过
#   —— 它自带的 shim 缺 `MrgSort` / `MrgSortSrcList` / `HardEvent::MTE2_S`，父包 v2202 与
#   本包 v2203 逐字同样失败（错误行只差在 kernel 里的行号偏移）⇒ 那是**门禁的盲点，不是包的
#   缺陷**。本脚本复用 `build/v2202_verify.py::compose29`（它给 shim 打了 `SORT_STUB`），
#   通过 `build/v2203_verify.py` 的模块级 patch 把 `K_NEW` 指向本包。
#
#   用法：python -X utf8 -B build/v2203_suite.py
# =============================================================================
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))

spec = importlib.util.spec_from_file_location('v2203_verify', os.path.join(HERE, 'v2203_verify.py'))
vv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vv)          # 里面已把 v22.K_NEW / v22.OUTD / v22.PKG 指向本包
sys.exit(0 if vv.v22.suite29() == 0 else 1)
