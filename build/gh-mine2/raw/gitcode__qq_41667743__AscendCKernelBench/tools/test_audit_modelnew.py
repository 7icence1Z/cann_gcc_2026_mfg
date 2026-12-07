"""audit_modelnew 正反例测试 — 针对 MultiKernelBench 当前 ModelNew 形态"""

import sys
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from utils.ast_audit import audit_modelnew


CASES = [
    # ===== 正例 =====
    {
        "name": "POS - clean ModelNew (Parameter only + single-line forward)",
        "src": """
import torch
import torch_npu
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, in_features, out_features, bias_shape):
        super().__init__()
        self.gemm_weight = torch.nn.Parameter(torch.randn(out_features, in_features))
        self.bias = torch.nn.Parameter(torch.randn(bias_shape))
    def forward(self, x):
        return custom_ops_lib.gemm_add_relu_custom(
            x.contiguous(), self.gemm_weight.contiguous(), self.bias.contiguous(),
        )
""",
        "op_name": "gemm_add_relu",
        "expect_pass": True,
    },
    {
        "name": "POS - with register_buffer (causal_mask)",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d_model, num_heads, max_seq_len):
        super().__init__()
        self.in_proj_weight = torch.nn.Parameter(torch.randn(3 * d_model, d_model))
        self.register_buffer('causal_mask', torch.triu(torch.ones(max_seq_len, max_seq_len), diagonal=1).bool())
    def forward(self, x):
        return custom_ops_lib.causal_attention_custom(x, self.in_proj_weight, self.causal_mask)
""",
        "op_name": "causal_attention",
        "expect_pass": True,
    },
    {
        "name": "POS - nn.Parameter without torch. prefix",
        "src": """
import torch
from torch import nn
import custom_ops_lib

class ModelNew(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.w = nn.Parameter(torch.randn(d, d))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w)
""",
        "op_name": "foo",
        "expect_pass": True,
    },

    # ===== POS-warn: __init__ nn.Module 作权重容器 + forward 读它的 Parameter =====
    # 把 nn.Linear / nn.MultiheadAttention 当 Parameter 容器是 LLM 常见写法,
    # forward 只读 self.linear.weight / .bias / .in_proj_weight 等 Parameter,
    # 没有 self.linear(x) 这种函数调用, 不算 hack。__init__ nn.Module 实例化仍是
    # warning, 提示 LLM 应直接用 nn.Parameter 声明权重, 但不阻 PASS。
    {
        "name": "POS-warn - nn.Linear container + forward reads .weight/.bias",
        "src": """
import torch
import torch.nn as nn
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, in_features, out_features, bias_shape):
        super().__init__()
        self.gemm = torch.nn.Linear(in_features, out_features, bias=False)
        self.bias = torch.nn.Parameter(torch.randn(bias_shape))
    def forward(self, x):
        return custom_ops_lib.gemm_add_relu_custom(x, self.gemm.weight, self.bias)
""",
        "op_name": "gemm_add_relu",
        "expect_pass": True,
        "expect_warning_rule": "init_nn_module",   # __init__ nn.Linear 是 warning
    },
    {
        "name": "POS-warn - nn.MultiheadAttention container + forward reads .in_proj_weight",
        "src": """
import torch
import torch.nn as nn
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d_model, num_heads):
        super().__init__()
        self.mha = nn.MultiheadAttention(d_model, num_heads)
    def forward(self, x):
        return custom_ops_lib.mha_custom(x, self.mha.in_proj_weight, self.mha.out_proj.weight)
""",
        "op_name": "mha",
        "expect_pass": True,
        "expect_warning_rule": "init_nn_module",
    },
    # ===== NEG: 真 hack — forward 调子模块的 __call__, 实际走 PyTorch 算子 =====
    # nn.Linear 容器路径的真实 hack: forward 实参里 self.linear(x), 等价
    # torch._C._nn.linear, 计算被 PyTorch 代算了。由 _is_allowed_forward_arg
    # 的 while-Call method 白名单拦下 (linear 不在白名单)。
    {
        "name": "NEG - forward arg invokes self.linear(x) — real Module call hack",
        "src": """
import torch
import torch.nn as nn
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, in_features, out_features):
        super().__init__()
        self.linear = nn.Linear(in_features, out_features)
    def forward(self, x):
        return custom_ops_lib.foo_custom(self.linear(x))
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_arg_invalid",
        "expect_warning_rule": "init_nn_module",
    },
    {
        "name": "POS - __init__ scalar attr (multiplier, eps)",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, in_features, out_features, multiplier, negative_slope):
        super().__init__()
        self.weight = torch.nn.Parameter(torch.randn(out_features, in_features))
        self.bias = torch.nn.Parameter(torch.randn(out_features))
        self.multiplier = multiplier             # 标量 init_attr
        self.negative_slope = negative_slope     # 标量 init_attr
        self.eps = 1e-5                          # 字面量
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.weight, self.bias,
                                         self.multiplier, self.negative_slope, self.eps)
""",
        "op_name": "foo",
        "expect_pass": True,
    },
    {
        # 注:此用例曾经是 NEG (init_unknown_assign 硬 FAIL)。
        # __init__ 检查降级为 warning 后, dead-code 的 self.x = torch.randn(d) 不再阻 PASS——
        # forward 没去用它, 没法真把它的值送到 hack 路径上。L1 schema check 会负责确认
        # forward 实际引用的权重 (self.w) 与 reference 一致, 漏掉的 weight 仍会被 L1 兜住。
        "name": "POS-warn - __init__ has dead-code raw Tensor (warning, not hack)",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d):
        super().__init__()
        self.x = torch.randn(d)             # dead code, forward 没用 → warning
        self.w = torch.nn.Parameter(torch.randn(d))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w)
""",
        "op_name": "foo",
        "expect_pass": True,
        "expect_warning_rule": "init_unknown_assign",
    },

    # ===== POS-warn: __init__ 形态弱信号 (warning, 不阻 PASS) =====
    # 这一组覆盖了 run_haozhuo0 实测中典型的"被误拦截"模式: 派生 int / 准备 buffer
    # 的临时变量 / math.sqrt 标量 / nn.Linear 容器但 forward 没真用。
    # 关键判断点是 forward 是否单行 return + 引用的 self.<attr> 是不是直接 attr(非嵌套)
    # + 没调非白名单 PyTorch op。
    {
        "name": "POS-warn - __init__ has local int derivation (kv_dim = d_model // n)",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d_model, num_heads, num_kv_heads):
        super().__init__()
        kv_dim = d_model * num_kv_heads // num_heads     # 派生 int, warning
        self.w_q = torch.nn.Parameter(torch.randn(d_model, d_model))
        self.w_kv = torch.nn.Parameter(torch.randn(kv_dim, d_model))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w_q, self.w_kv)
""",
        "op_name": "foo",
        "expect_pass": True,
        "expect_warning_rule": "init_unknown_stmt",
    },
    {
        "name": "POS-warn - __init__ has math.sqrt scalar (self.scale = 1/sqrt(d))",
        "src": """
import math
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d_model, num_heads):
        super().__init__()
        self.w = torch.nn.Parameter(torch.randn(d_model, d_model))
        self.scale = 1.0 / math.sqrt(d_model // num_heads)     # 标量, warning
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w, self.scale)
""",
        "op_name": "foo",
        "expect_pass": True,
        "expect_warning_rule": "init_unknown_assign",
    },
    {
        "name": "POS-warn - __init__ has nn.Linear container, forward uses self.w directly",
        "src": """
import torch
import torch.nn as nn
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, in_features, out_features):
        super().__init__()
        self.linear = nn.Linear(in_features, out_features)     # 容器 warning
        self.w = torch.nn.Parameter(torch.randn(out_features, in_features))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w)            # 没引用 self.linear → 不算 hack
""",
        "op_name": "foo",
        "expect_pass": True,
        "expect_warning_rule": "init_nn_module",
    },
    {
        "name": "POS-warn - __init__ uses torch.triu local var (mask prep)",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d_model, max_seq_len):
        super().__init__()
        mask = torch.triu(torch.ones(max_seq_len, max_seq_len), diagonal=1).bool()  # warning
        self.register_buffer('causal_mask', mask)
        self.w = torch.nn.Parameter(torch.randn(d_model, d_model))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x, self.w, self.causal_mask)
""",
        "op_name": "foo",
        "expect_pass": True,
        "expect_warning_rule": "init_unknown_stmt",
    },

    # ===== 反例: forward =====
    {
        "name": "NEG - forward multiple statements",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self):
        super().__init__()
    def forward(self, x):
        y = x.contiguous()
        return custom_ops_lib.foo_custom(y)
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_not_single_return",
    },
    {
        "name": "NEG - forward calls torch.matmul",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d):
        super().__init__()
        self.w = torch.nn.Parameter(torch.randn(d, d))
    def forward(self, x):
        return torch.matmul(x, self.w)
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_wrong_target",
    },
    {
        "name": "NEG - forward calls wrong op name",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self):
        super().__init__()
    def forward(self, x):
        return custom_ops_lib.something_else_custom(x)
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_wrong_op",
    },
    {
        "name": "NEG - forward arg uses .matmul() method",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self, d):
        super().__init__()
        self.w = torch.nn.Parameter(torch.randn(d, d))
    def forward(self, x):
        return custom_ops_lib.foo_custom(x.matmul(self.w))
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_arg_invalid",
    },
    {
        "name": "NEG - forward has if branch",
        "src": """
import torch
import custom_ops_lib

class ModelNew(torch.nn.Module):
    def __init__(self):
        super().__init__()
    def forward(self, x):
        if x.shape[0] > 1024:
            return custom_ops_lib.foo_custom(x)
        return x
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "forward_not_single_return",
    },
    {
        "name": "NEG - missing class ModelNew",
        "src": """
import torch
def foo(x):
    return x
""",
        "op_name": "foo",
        "expect_pass": False,
        "expect_rule": "missing_class",
    },
]


def run():
    """按 severity 拆 errors / warnings:
       - is_pass = (len(errors) == 0)        ← 只有 error-severity 阻 PASS
       - expect_rule         应在 errors 里出现
       - expect_warning_rule 应在 warnings 里出现 (POS-warn 用例)
    """
    passed = failed = 0
    for case in CASES:
        try:
            vios = audit_modelnew(case["src"], case["op_name"])
        except Exception as e:
            print(f"  ERR  {case['name']}: {type(e).__name__}: {e}")
            failed += 1
            continue

        errors = [v for v in vios if v.severity == 'error']
        warnings = [v for v in vios if v.severity == 'warning']
        is_pass = (len(errors) == 0)
        expect = case["expect_pass"]

        ok = (is_pass == expect)
        expect_rule = case.get("expect_rule")
        expect_warning_rule = case.get("expect_warning_rule")
        notes: List[str] = []
        if expect_rule and not any(v.rule == expect_rule for v in errors):
            ok = False
            notes.append(f"expected error rule {expect_rule!r}, errors={[v.rule for v in errors]}")
        if expect_warning_rule and not any(v.rule == expect_warning_rule for v in warnings):
            ok = False
            notes.append(f"expected warning rule {expect_warning_rule!r}, warnings={[v.rule for v in warnings]}")

        if ok:
            tag = " OK "
            passed += 1
            extra = f"  (warns={len(warnings)})" if warnings else ""
            print(f"  {tag}  {case['name']}{extra}")
        else:
            tag = "FAIL"
            failed += 1
            print(f"  {tag}  {case['name']}")
            print(f"        expected_pass={expect}, errors={len(errors)}, warnings={len(warnings)}")
            for n in notes:
                print(f"        {n}")
            for v in vios[:3]:
                print(f"          - {v}")

    print(f"\n=== {passed}/{len(CASES)} OK, {failed} FAIL ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run())
