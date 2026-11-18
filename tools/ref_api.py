# -*- coding: utf-8 -*-
"""ref_api —— `tools/radius_ref.py` 的稳定接口层（适配器）。

背景：`tools/radius_ref.py` 由 ref-engine 重写后接口变了（`CASE` namedtuple、`MATRIX_NAMES`），
而 `tools/cell_diff.py`、`build/cell_probe.py`、判题前的 S6 门禁都按旧接口写。
本文件把差异收在一处，两边都不用改语义：

  * `Case`：包装 namedtuple，补出派生属性 `n/m/d/bx/by/px/py/E`；
  * `MATRIX_BY_NAME`：按格名取格；
  * `gen_case`：把 `same_set` 映射成 `same_points`，丢掉对方不认识的参数；
  * `dump_case`：自动解包回 namedtuple（对方函数只认自己的类型）。

⚠️ 只做转接，不做任何语义解释——格的定义只能有 `radius_ref.py` 一个来源。
"""
import importlib.util
import inspect
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_REF = os.path.join(_HERE, "radius_ref.py")
_spec = importlib.util.spec_from_file_location("radius_ref", _REF)
ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ref)


class Case(object):
    """把 ref 的 CASE 补成带派生属性的对象；原字段一律透传。"""

    __slots__ = ("_c",)

    def __init__(self, c):
        self._c = c

    def __getattr__(self, name):
        return getattr(self._c, name)

    # ---- 派生属性（全部由字段算出，不引入新语义） ----
    @property
    def n(self):
        return int(len(self._c.x))

    @property
    def m(self):
        return int(len(self._c.y))

    @property
    def d(self):
        x = self._c.x
        return int(x.shape[1]) if getattr(x, "ndim", 1) > 1 else 1

    @property
    def bx(self):
        return int(len(self._c.ptr_x) - 1)

    @property
    def by(self):
        return int(len(self._c.ptr_y) - 1)

    @property
    def px(self):
        return self._c.ptr_x

    @property
    def py(self):
        return self._c.ptr_y

    @property
    def E(self):
        """输出元素总数 = M * K（判题 precision 的分母是 2E）。"""
        return int(self.m * int(self._c.k))

    def __repr__(self):
        return ("Case(n=%d m=%d d=%d k=%d r=%s ign=%d %s bx=%d by=%d E=%d)"
                % (self.n, self.m, self.d, int(self._c.k), self._c.r,
                   int(bool(self._c.ignore_same)), self._c.dtype, self.bx, self.by, self.E))


def load_case(path):
    return Case(ref.load_case(path))


def load_out(path):
    return ref.load_out(path)


def dump_case(case, path):
    return ref.dump_case(case._c if isinstance(case, Case) else case, path)


def dump_out(arr, path):
    return ref.dump_out(arr, path)


def golden(case, cell):
    return ref.golden(case._c if isinstance(case, Case) else case, cell)


def _cells():
    out = []
    for i, c in enumerate(ref.MATRIX):
        if isinstance(c, dict):
            nm = c.get("name") or ref.MATRIX_NAMES[i]
        else:
            nm = ref.MATRIX_NAMES[i] if i < len(ref.MATRIX_NAMES) else str(c)
        out.append((nm, c))
    return out


MATRIX = [c for _, c in _cells()]
MATRIX_NAMES = [nm for nm, _ in _cells()]
MATRIX_BY_NAME = dict(_cells())

_GEN_ARGS = None


def gen_case(**kw):
    """转接 `gen_case`：`same_set`→`same_points`，其余按对方签名过滤。"""
    global _GEN_ARGS
    if _GEN_ARGS is None:
        try:
            _GEN_ARGS = set(inspect.signature(ref.gen_case).parameters)
        except (TypeError, ValueError):
            _GEN_ARGS = set()
    kw = dict(kw)
    if "same_set" in kw:
        kw["same_points"] = kw.pop("same_set")
    has_var = any(p.kind is inspect.Parameter.VAR_KEYWORD
                  for p in inspect.signature(ref.gen_case).parameters.values())
    if not has_var:
        kw = {k: v for k, v in kw.items() if k in _GEN_ARGS}
    return ref.gen_case(**kw)


def __getattr__(name):
    return getattr(ref, name)


if __name__ == "__main__":
    print("格数 %d；前 5 格: %s" % (len(MATRIX_NAMES), MATRIX_NAMES[:5]))
    c = gen_case(seed=7, n=40, m=12, d=2, bx=2, by=3, k=4, r=1.0)
    c = Case(c) if not isinstance(c, Case) else c
    print("样例用例: %r" % (c,))
    print("golden 形状: %s" % (golden(c, MATRIX_NAMES[0]).shape,))
