# 任务④：给 sim-stub 加"可选字段表"（`a.r` 这类新成员不再被静默漏填）

## 0. 问题

`RadiusCoreArgs` 是 kernel 侧入参结构体。本地**没有真的 host** 去填它，于是每个"模拟驱动"各自手写一份
`a.m = ...; a.r2 = ...;`：

| 驱动 | 位置 | 会不会填 `a.r` |
|---|---|---|
| `radius_hostsim.py`（hostsim / IO 模式 / `--all`） | `tools/radius_hostsim.py:326-349`（`RadiusCoreArgs a;` 后逐字段赋值） | ❌ 不填 |
| `build/shapemeter/casediff.py`（逐用例逐 bn 对拍） | 复用 hostsim 的 `DRIVER` 文本 | ❌ 不填 |
| `build/shapemeter/preflight.py` / `tools/cell_diff.py` | 走 hostsim 的 IO 模式 | ❌ 不填 |
| `tools/contract_oracle.py` | **真的跑 `SetTiling`**（`td.r = c.r`） | ✅ 填 |

后果：v202 把门控从 `r2 > 0` 改成 `r > 0 || r2 > 0`，而 `r = 1e-30` 时 `r2 = r*r` 下溢成 `0` ⇒
**只有真 host 的那条路（oracle）能看见第三处修改**；本地其余 5 个工具上它是死代码
（实测 `build/shapemeter/_probe_ar_stub.py`：`RadiusCoreArgs a;` ⇒ `a.r == 0`、`a.r2` 是未初始化栈值 `2.7e-34`）。
⇒ 只要将来再加一个入参成员，同样的坑会再踩一次，而且**没有任何工具会报错**。

## 1. 做法：登记式字段表（不猜、不扫全文件）

**唯一登记处**：`tools/radius_ref.py`

```python
STUB_FIELDS = (
    ('r',  r'\bfloat\s+r\s*[;=]',  'a.r = c.r;',                                   'CASE.r 原值'),
    ('r2', r'\bfloat\s+r2\s*[;=]', 'a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;',     'host 口径：r<=0 记 0'),
)
REQUIRED_STUB_FIELDS = ('r', 'r2')          # kernel 门控真读的成员，selftest 兜底
def stub_assignments(case=None): ...        # [(成员名, C++ 语句, 定义正则)]
def stub_lines(names): ...                  # 按成员名过滤，保持登记顺序
```

**使用处**：`build/shapemeter/casediff.py`

```python
OPTIONAL_ANCHOR = re.compile(r'^(\s*)a\.r2\s*=.*$', re.M)

def inject_optional_fields(core, drv):
    for name, member_re, stmt, _src in ref.STUB_FIELDS:
        if re.search(member_re, core) is None:   # kernel 没这个成员 ⇒ 一个字都不改
            continue
        if re.search(r'\ba\.' + re.escape(name) + r'\s*=', drv):   # 驱动自己填了
            continue
        ...  # 插在 `a.r2 = ...` 之后，与 host 的 SetTiling 同序
```

三条设计约束（都是为了"默认行为零改动"）：

1. **只有 kernel 结构体真的声明了该成员才注入**（用定义正则去 `extract_core()` 的结果里找）。
   v115 的结构体没有 `float r;` ⇒ 驱动文本**逐字节不变**。
2. **驱动已经自己填了就不动**（`\ba.r\s*=` 存在 ⇒ skip）。将来 hostsim 补上这一行，本注入自动让位、不会重复赋值。
3 插入点在 `a.r2 = ...` 之后，与 `op_host` 的 `SetTiling`（`tiling->r = r;` L65、`tiling->r2 = ...` L68）同序。

## 2. 证明一：文本层（`_ar_field_demo.py` A 段）

```
v202  结构体有 float r ? yes     注入：a.r = c.r;   驱动文本是否与原始相同：已改
v115  结构体有 float r ? no      注入：无            驱动文本是否与原始相同：相同（零改动）
```

## 3. 证明二：行为层（同一份 v202 kernel，只换驱动；`_ar_field_demo.py` B/C 段）

用例：`n=8 m=8 bx=2 by=2 k=3 r=1e-30 same_points=True`（全重合点 ⇒ 每查询都有 `d2 == 0` 的邻居）

| 驱动 | 命中槽数 | == 参考实现（门控 `r>0`） | == 全空（门控 `r2>0`） |
|---|---|---|---|
| **注入前**（照旧） | **0** | False | **True** ⇒ 证明 `a.r` 没被填 |
| **注入后**（本改动） | **8** | **True** | False |

⇒ 这就是"`a.r` 漏填"对本地读数的全部影响，也说明本改动**确实**把 v202 的第三处修改带进了 stub 侧。

## 4. 证明三：no-regression（`_s6_regress_ar.py`，口径同 `_s6_regress.py`）

对同一份 kernel，`tools/cell_diff.py` 的汇总表（**50 格** × 12 条 S6 用例的错元素数）在改动前后逐格比对：

```
== v115-suffixlocal: 50 格 before / 50 格 after
   nearest  before: ['suffix-attrlocal-global-scan'] = 0
   nearest  after : ['suffix-attrlocal-global-scan'] = 0
   farthest before: full-local-local-dist = 810   farthest after: full-local-local-dist = 810
   added: none   removed: none   changed counts: none
   verdict: UNCHANGED
== v202-faithful: 50 格 before / 50 格 after
   nearest  before: ['closed-attr-global-scan'] = 0
   nearest  after : ['closed-attr-global-scan'] = 0
   farthest before: full-none-local-dist = 829   farthest after: full-none-local-dist = 829
   added: none   removed: none   changed counts: none
   verdict: UNCHANGED
RESULT: PASS 50 格逐格不变、最近/最远格的名字与距离都不变
```

> 口径说明：`AGENTS.md`/旧 `_s6_regress.py` 里说的"49 格"是加 `start` 维**之前**的数目；
> `radius_ref.MATRIX` 现在有 **50** 格（多了 `suffix-attrlocal-global-pystart`）。本报告按**当前 50 格全量**比，
> 比"49 格"更严（多覆盖了新增的那一格）。

另两条旁证：

| 检查 | 读数 |
|---|---|
| `python tools\radius_ref.py --selftest` | **25/25 PASS**（新增 `check_stub_fields`：必需成员齐全、正则不会把 `r2` 误判成 `r`、过滤逻辑正确） |
| `python build\shapemeter\casediff.py --base v115 --cmp v202`（改动后重跑） | 与改动前的存档逐行相同（除耗时数字 1.3s→1.5s / 2.6s→2.8s）⇒ `B==1` 与 `B>1` 的差集表**一字未变** |

## 5. 以后怎么用（给下一个改 kernel 的人）

1. 给 `RadiusCoreArgs` 加成员 ⇒ 在 `tools/radius_ref.py::STUB_FIELDS` 里加一行
   `(成员名, 定义正则, C++ 赋值模板, 取值来源)`，并把"kernel 门控真读的成员"补进 `REQUIRED_STUB_FIELDS`。
2. 跑 `python tools\radius_ref.py --selftest`（新成员的正则必须能匹配 `float <name>`、且不能误匹配别的成员）。
3. 跑一次 `python build\shapemeter\_s6_regress_ar.py`：先 cell_diff 出 before/after 表，再比对 ⇒ **50 格必须逐格不变**；
   若变了，说明这次改动真的改了语义（那就要按"单变量"重新归因，而不是当成工具的锅）。
4. **别指望 cell_diff/S6 覆盖新成员**：`tools/cell_diff.py` 仍走 hostsim 的 IO 模式（不注入）。
   新成员若影响语义，S6 会"看不到"，唯一能看见的仍是 `tools/contract_oracle.py`（真 `SetTiling`）。
   ⇒ 新成员上线时，**至少要有一发 oracle 用例**证明它被覆盖（v202 的 `#35 ex_r_underflow` 就是先例）。

## 6. 证据文件

- `build/shapemeter/_ref_selftest_stub.txt`（25/25 自检）
- `build/shapemeter/_cell_before_ar_v115-suffixlocal.txt` / `_cell_after_ar_v115-suffixlocal.txt`
- `build/shapemeter/_cell_before_ar_v202-faithful.txt` / `_cell_after_ar_v202-faithful.txt`
- `build/shapemeter/_s6_regress_ar.txt`（50 格逐格不变）
- `build/shapemeter/_ar_field_demo.txt`（文本层 + 行为层 before/after）
- `build/shapemeter/_casediff_v115_v202_after_ar.txt`（与旧存档逐行相同）
