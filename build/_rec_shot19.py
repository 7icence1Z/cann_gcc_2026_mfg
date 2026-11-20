# -*- coding: utf-8 -*-
"""把第 19 炮（v242b-nofix3 = Compile Error）的读数与诊断写进：
  ① ops/radius/v242b-nofix3/NOTES.md  §5 / §6
  ② build/overnight/FIRE_1118.md      §4.30
全部 LF，写完做体检（无 \r、无非 \n\t 的控制字符）。"""
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SID = '6afd098e6bd0f9be37c31494'
TS = '2026-11-18 10:12:32'

NOTES_ADD = """
---

## §5 实测读数（第 19 炮，`2026-11-18 10:12:32`）

| 项 | 值 |
|---|---|
| sid | `6afd098e6bd0f9be37c31494` |
| 判题结果 | **`Compile Error`**（`number=#None`、`score=None`、`verdict=None`） |
| 用例 1–8 | 全部 `Compile Error` / `Skipped`，**无任何 µs、无任何 precision** |
| 机时 | 未进入运行阶段 ⇒ 没有速度数据点 |
| 上传 4 文件 | kernel `C0335B8BDFA2F57FFBC03BEFEC00523C` 23093 B / tiling_h `2C733EB4E4248980ABE542AA7397C4A0` 1292 B / tiling_key `523A7B56A20F07A04325F8B36EF3FD66` 344 B / host `32F6C70EBE451F2C9DC9E4AB00D1721B` 6894 B |
| 门禁（发射前） | `RESULT: PASS 可以提交`（`build/_v242b_gate.log`；S1/S2/S3/S6/S4 全 OK，S6 = `wrap-attrlocal-global-scan`） |

⇒ **这是 60 炮里第一次撞到"编译期"失败**（此前全部是 WA/Pass）。台账三要素里"用例 1 µs / 用例 2 precision"
**本次为空是判题结果本身的性质，不是漏记**（`build/shotlog.tsv` 对应行由 `tools/shots.py sync` 回填成
`Compile Error`；`shots_verify.py` 口径见 §6.3）。

## §6 编译错误归因（**没有拿到编译器原文，以下是有证据的排除法，不是结论**）

### §6.1 判题端不返回编译日志
`GET /api/submissions/<sid>` 只给 `status/number/score/verdict` 与 8 行用例表，**没有 `stderr`/`compile_log` 字段**
（`build/_raw_sub.py` 全字段 dump，2026-11-18 10:1x；平台当时还间歇 502）。⇒ 只能本地二分。

### §6.2 唯一新增的 `ge::` 符号 = `ge::DT_BFLOAT16`（**主嫌**）
`v242` 相对 `v218` 的 host 改动只有两处（`build/_d242b.diff` 逐行看）：
1. `tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u);`
2. `OpDef` 里 x/y 的 `DataType({..., ge::DT_BFLOAT16})`，以及 ptr_x/ptr_y/out 补到 3 项。

而 `v236-dgeneric` 的 host **与 `v218` 逐字节相同**（已 diff 证明，0 行差异）⇒ 本机所有从未发过的包里，
**只有 bf16 这条线引入了 `ge::` 的新枚举**。CANN 的 `ge` 命名空间里这一族的标准拼写是 **`ge::DT_BF16`**；
`DT_BFLOAT16` 若在该版本头文件里不存在，就是一条 `xxx is not a member of ge` 的**编译期**错误，
与本炮"编译期、且唯一新增符号"的两个特征完全吻合。

### §6.3 二分计划（每一炮都算数，别乱枪打）
- **第 20 炮 = `v236-dgeneric`**（host 与 `v218` 逐字节相同，kernel 只多"通用 D"一段）：
  - 编译通过 ⇒ `DT_BFLOAT16` 是元凶，且通用 D 段无编译问题；
  - 又挂 ⇒ 元凶在"通用 D"段（下一发退回纯 `v218` 复查，逐段二分）。
- bf16 若要重启：改用 **`ge::DT_BF16`**（标准拼写）单独发一炮验证，**不要**和别的改动捆在一起。
- ⚠️ **纪律补充（写进 AGENTS.md 那条 10 min 规则里）**：本机没有 AscendC 工具链（`ccec`/`bisheng`/`atc` 全无，
  仓内 `CMakeLists.txt` 只写 `set(ASCEND_COMPUTE_UNIT ascend910b)`）⇒ **"本地门禁 PASS" 从来不含真机编译**。
  凡新增 `ge::`/`AscendC::` 符号、新增模板特化、新增运行期循环的包，**首次发射就是编译测试**，
  要按"可能整炮白费"来安排队列（先发最小增量的包）。

### §6.4 对 bf16 支持的影响（诚实结论）
本炮**没有**证明 bf16 代码有错，只证明"整包在判题机上编译不过"。
`v241-bf16`（bf16 单点包）至今**一炮未发**，因此 **bf16 支持在整个项目里从未被真机验证过**——
`v241/NOTES.md` §3 那句"S6 对 dtype 零分辨率"要按此读：它连"能编译"都还没有证据。
"""

FIRE_ADD = """
### §4.30 第 19 炮（`v242b-nofix3`，`2026-11-18 10:12:32`）—— **`Compile Error`**，60 炮里第一次

| 项 | 值 |
|---|---|
| 包 | [`v242b-nofix3`](../ops/radius/v242b-nofix3/NOTES.md)（= `v242-robust` 退掉"`by>bx` 兜底"那一处，好让 S6 归到 `wrap-attrlocal-global-scan`） |
| sid | `6afd098e6bd0f9be37c31494` |
| 用例 1 | **无**（`Compile Error`，判题未进入运行阶段） |
| 用例 2–8 | 无（`Skipped`） |
| 门禁 | `RESULT: PASS 可以提交`（`build/_v242b_gate.log`） |

**这次的教训不是语义，而是工程**：
1. **本地门禁不含真机编译。** `pre_submit.py` 的 S1–S6 全部是源码级/CPU 模拟级检查，
   本机没有 `ccec`/`bisheng`（`Get-Command` 空、无 `ASCEND_HOME`）⇒ **新增 `ge::` 符号的包，首次发射就是编译测试**。
2. **主嫌 = `ge::DT_BFLOAT16`**（CANN 标准拼写应为 `ge::DT_BF16`）。证据：`v236-dgeneric` 的 host 与 `v218`
   逐字节相同，而本包是唯一引入新 `ge::` 枚举的包（`build/_d242b.diff`）。
3. **二分第二发 = `v236-dgeneric`**（host 零改动 + 只有"通用 D"一段新 kernel）：编译过 ⇒ 元凶锁定 bf16 的两处；
   又挂 ⇒ 元凶在通用 D 段。**绝不把 bf16 与别的改动捆在一炮里重试。**
4. **台账口径**：这一行"用例 1 µs / 用例 2 precision"为空是**判题结果的性质**，不是漏记；
   `build/shotlog.tsv` 里该行由 `tools/shots.py sync` 回填为 `Compile Error`（平台 502 恢复后补同步）。
5. **对队形的含义**：`v242`（bf16 + 通用 D + `by>bx` 兜底）作为"最终交付包"的地位**降级**——
   它连编译都没过。当前**唯一"真机证明能编译且用例 1 稳定 Pass"的语义包仍然是 `v218-wrapscan`**。
"""


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = open(p, 'rb').read()
    assert b.count(b'\r\n') == 0, p
    bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad[:5])
    print('%-52s %6d B  行 %d' % (p, len(b), s.count('\n') + 1))


p1 = ROOT + r'\ops\radius\v242b-nofix3\NOTES.md'
t = rd(p1)
assert '## §5 实测读数' not in t, '已经写过了'
wr(p1, t.rstrip('\n') + '\n' + NOTES_ADD)

p2 = ROOT + r'\build\overnight\FIRE_1118.md'
t = rd(p2)
assert '§4.30' not in t, '已经写过了'
wr(p2, t.rstrip('\n') + '\n' + FIRE_ADD)
