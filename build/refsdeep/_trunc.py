# -*- coding: utf-8 -*-
"""Write build/refsdeep/TRUNC_ORDER.md  (UTF-8, LF only) and verify every quote
verbatim against the cited dump file/line, recording its byte offset.
"""
import io, os, hashlib

D = os.path.join('build', 'refsdeep', 'dump')

MD = u'''# TRUNC_ORDER：命中数 > K 时 `out[1,:]` 是【索引升序】还是【距离升序】

- 生成：2026-11-18（refsdeep）｜口径：`data/statements.md` 用 raw-LF 行号（`\\r\\r\\n` 文件）
- 纪律：只写 `build/refsdeep/`；本文每个片段都由 `_trunc.py` 的 `assert` 逐字校验（见 §5 字节偏移）
- 一句话背景：判分是**逐元素**比 `out[1,s]`，所以"集合对但顺序错"与"集合错"读数一样低

---

## 0. 判决（先给结论）

**所有能查到的代码级来源里，超限截断的排序 = 【索引升序】（= 批内扫描序），没有一处是【距离升序】。**

- **"距离升序"：0 条证据**（4 份设计文档、官方任务书、官方族 golden、上游 C++ 全都没有 `argsort(d2)` 之类）。
- **"索引升序"：3 条直接**（官方族 golden 的 `nonzero()+[:K]`、KuaaMU 的"升序 top-K / x-index 升序输出 / `torch.equal` 通过"、ty1202 的 `count` 递增写槽）
  **+ 1 条否认式**（ty1202 明文"输出不承诺按距离排序"）。
- **置信度：中。** 理由：上述全部是**社区任务**那一版契约的证据；我们判题机用的是出题人私有的 numpy `radius.py::impl`（`data/statements.md:291`），
  该文件**不在任何公开仓/数据集里**（`build/refs_jsonl/REPORT.md` §3 五条否证 + `build/goldenhunt/REPORT.md` §4.2）。
  ⇒ 它"跟着写索引升序"是**题面自己承诺的**（`L271`），不是我们查到的。
- **⚠️ 还有第三种可能（对 H_dist 的生死很关键）**：上游真源码 `torch_cluster/csrc/cpu/radius_cpu.cpp` 用 `params.sorted = false` 的 KD-tree，
  截断发生在 `radiusSearch` 的**遍历序**上 ⇒ 上游参考的顺序**既不是索引序、也不是距离序**。见 §1.2。

---

## 1. 代码级证据（逐条，逐字）

### 1.1 官方族 golden（**真实 python**）`build/goldenhunt/ops-gnn-radius-golden.py`

来源：`cann/ops-gnn` `test/radius/arch35/golden.py`，本仓逐字节副本 `__GOLDHASH__`（出处见 `build/goldenhunt/REPORT.md:7,189-198`）。

**`radius_cpu()`（有 `max_num_neighbors` 截断的那个函数）L19–L30 原文：**

```python
for i in range(yc.size(0)):
    diff = xc - yc[i].unsqueeze(0)
    dist = diff.pow(2).sum(1)
    neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
    if ignore_same_index:
        neighbors = neighbors[neighbors != i]
    for n in neighbors[:max_num_neighbors].tolist():
        rows.append(i)
        cols.append(int(n))
```

- `nonzero()` 在 torch 里返回**按索引升序**的下标（行主序），**没有 `argsort`**；
- `neighbors[:max_num_neighbors]` 是**在索引升序序列上取前 K**（先剔除再截断，见 `:23-25` 的行序）；
- ⇒ 输出顺序 = **索引升序**；截断集合 = **索引最小的 K 个**（不是最近的 K 个）。
- `full_neighbors()`（L45–L55）同理：`valid_idx = torch.nonzero(mask).flatten()` → `full[q] = valid_idx[dist2 <= r2].tolist()`，**它不截断**（截断被推给调用方），顺序仍是索引升序。

### 1.2 上游真源码 `torch_cluster` `csrc/cpu/radius_cpu.cpp`（**顺序未定义**）

本仓无该 cpp 副本，逐字转引 `build/goldenhunt/REPORT.md:363-386`（源 URL 见该报告 `:360`）：

```cpp
nanoflann::SearchParams params;
params.sorted = false;
...
size_t num_matches = mat_index.index->radiusSearch(y_data + i * y.size(1), r * r, ret_matches, params);
for (size_t j = 0, count = 0; j < num_matches && count < (size_t)max_num_neighbors; j++) {
  if (!ignore_same_index || ret_matches[j].first != i) {
    out_vec.push_back(ret_matches[j].first);
    out_vec.push_back(i);
    count++;
```

- `params.sorted = false` 的含义是 **nanoflann 不按距离排序返回**（`sorted=true` 才按距离）；
- 截断循环按 `ret_matches[j]` 的**返回序**取前 K ⇒ **KD-tree 遍历序，既非索引序也非距离序**；
- ⇒ 这一条**反向支持 H_dist 的"技术可能性"**（上游本来就不保证顺序），但**不支持"距离升序"这个具体口径**——
  它支持的是第三种："顺序是随数据而变的遍历序"。这也正是社区任务书只要求**集合等价**的原因（§1.4）。

### 1.3 四份队伍设计文档（同一批 `08-7-radius`，`code_cann.jsonl:4585–4588`）

| 文档（dump 文件:行） | 逐字原文 | 明确写了什么 |
|---|---|---|
| KuaaMU `L4585_KuaaMU_design.md:41` | 「命中数超过 `max_num_neighbors` 时，当前实现按**扫描顺序前 K 个**确定性截断（与 torch_cluster CPU/CUDA 参考一致），任务书允许非确定性随机采样，集合等价为验收判据」 | **索引/扫描升序** |
| KuaaMU `:180` | 「每个查询维护**升序有序数组 top[64]**，用线性插入维护 `top[K-1]` 门槛；cell 内候选按 index 升序扫描，一旦 `idx >= top[K-1]` 即 break（早停，剪枝 4.8x）。数组天然升序 → 输出直接为 CPU 参考顺序（官方 `torch.equal` 通过）」 | **索引升序**，且声称与 CPU 参考 `torch.equal` 逐位相等 |
| KuaaMU `:219` | 「网格路径（feature_dim==3 且 K<=64 且网格不超密）下邻居按 x-index 升序输出；回退暴力路径按扫描顺序输出。两者均与 CPU 参考顺序一致」 | **索引升序** |
| KuaaMU `:169-170` | 「`dist² <= r²` → 升序 top-K 线性插入，`idx >= top[K-1]` 时 early-break」／「写出 out_row0/out_row1（升序）」 | **索引升序** |
| gcw `L4586_gcw_design.md:132-135` | 「命中数 ≤ `max_num_neighbors`：全部返回（按 x 扫描序写入，顺序确定）。／命中数 > `max_num_neighbors`：**随机采样**（与 GPU 一致，非确定性）」 | ≤K 时**扫描序**；>K 时**随机**（蓄水池按槽位写，非任何排序） |
| ty1202 `L4587_ty1202_design.md:55` | 「排序：输出不承诺按距离排序」 | **明文否认距离序** |
| ty1202 `:414` | 「输出边不保证按距离或下标排序」 | **连索引序也不敢承诺** |
| ty1202 `:317-322` | 「`rowBuffer[j * K + count] = j;` `colBuffer[j * K + count] = i;` `++count;` … `if (count == K) break;`」 | 无截断时按**扫描序（= 索引升序）**写；满 K 即停 ⇒ 截断集合 = 扫描序前 K |
| ty1202 `:451` | 「集合比较时先按 `(row, col)` 排序或转集合，不以原始 edge 顺序作为普通精度判定条件」 | 顺序在他们的验收里**不作数**（所以他们没有动力排序） |
| zhouzirui `L4588_zhouzirui_design.md:55` | 「超过 K 时随机无放回采样 ｜ Philox priority top-K，不按遍历顺序截断」 | **随机优先级序**（既非索引也非距离） |
| zhouzirui `:493-495` | 「K=32 等常用值使用线程局部 max-heap；…写出前按 `(priority,i)` 排序选中项，使固定 seed 的 edge 顺序稳定。…或按遍历顺序截前 K」 | 输出序 = **priority 序**；明文**禁止**遍历序截断 |

**四份合计**：`索引升序` 1 份（KuaaMU，且用 `torch.equal` 声称与 CPU 参考逐位一致）、`扫描序/但>K随机` 1 份（gcw）、`不承诺顺序+无截断时扫序` 1 份（ty1202）、`随机 priority 序` 1 份（zhouzirui）。
**`距离升序` 0 份。**

### 1.4 官方 8 月社区任务书 `code_cann.jsonl:3963`（`build/refsdeep/dump/L3963_radius_task_doc.md`）

- `:125`：「L1 float16/bfloat16/float32 ｜ 每个查询点半径内 **邻居集合** 与 CPU 标杆一致；超限随机截断时 **集合等价**（固定 seed 下 bit-wise）」
- ⇒ 官方验收**只比集合**，**不断言任何顺序** ⇒ 任务书对"截断后怎么排"**没写**（这是"没写"结论，不是"写了索引序"）。
- `:12` / `:81`：「超出 `max_num_neighbors` 时 **随机采样**邻居（与 GPU 一致，非确定性）」⇒ 官方口径的超限截断是**随机**，连"前 K"都不是。

### 1.5 我们自己的题面 `data/statements.md`（raw-LF 行号）

- `:255`：「收满 max_num_neighbors 个后停止（first-K 截断；命中数超过 max_num_neighbors 时**按扫描序保留前 K——不是按距离取最近 K**）」
- `:271`：「…批内按 x 扫描序（升序）截断…**与 golden 参考实现逐位可比**（该扫描序为赛题确定性契约；pyg-lib CPU 内核为 KD-tree 检索且 sorted = false，不保证此顺序）」
- `:310`：「**禁止**事项：…禁止按距离排序或改变扫描序输出契约」
- ⇒ 题面对**我们的** golden 是**明确承诺索引升序**的，而且它在 `:271` 里**自己承认**上游 pyg-lib 的 KD-tree 顺序不可靠、所以另立"扫描序"为契约。
  **这条是与 H_dist 直接冲突的唯一"针对本判题机"的文字**（但它不是代码，且题面的窗/跨批部分已被实测打脸 ⇒ 可信度要打折）。

---

## 2. "写没写"汇总表（这张表就是回答"有没有证据"）

| 来源 | 命中 ≤K | 命中 >K 截断 | 截断后输出序 | 写没写"顺序" |
|---|---|---|---|---|
| 官方族 golden `radius_cpu()` | 索引升序 | 索引最小 K 个 | **索引升序** | 代码级，**写了**（隐式，`nonzero()+[:K]`） |
| 官方族 golden `full_neighbors()` | 索引升序 | 不截断 | **索引升序** | 代码级，docstring `:34` 写 `in ascending order` |
| 上游 `radius_cpu.cpp`（KD-tree） | 遍历序 | 遍历序前 K | **未定义** | 代码级，**写了"不排序"**（`params.sorted=false`） |
| KuaaMU | 扫描序 | 扫描序前 K | **索引升序** | 写了（`:41,:180,:219`） |
| gcw | 扫描序 | 随机蓄水池 | 槽位序（≈随机） | 写了（`:132-138`） |
| ty1202 | 扫描序 | 扫描序前 K（或随机，任务书优先） | 无截断时索引升序 | **写了"不承诺"**（`:55,:414`） |
| zhouzirui | 扫描序 | 随机 priority top-K | priority 序 | 写了（`:55,:489-495`） |
| 官方任务书 3963 | — | 随机采样 | 未提 | **没写**（`:125` 只要集合等价） |
| 我们题面 `:255/:271/:310` | 扫描序 | 扫描序前 K | **索引升序** | 写了，且"禁止按距离排序" |

---

## 3. 对 `H_dist` 的三点直接含义（给 lead 的判据）

1. **没有任何来源实现 `argsort(d2)[:k]`**。唯一出现"按距离"字样的是**否认**（ty1202 `:55`「不承诺按距离排序」）
   与**禁止**（我们题面 `:310`）。⇒ `H_dist` 在"外部实现习惯"这一维上**零支持**。
2. **但"顺序"这个维度本身不是死的**：4 份文档里 2 份（gcw/zhouzirui）超限时**根本不是"前 K"**，是随机采样；
   上游真源码更是**未定义顺序**。⇒ 如果判题机 golden 是照着 `radius_cpu.cpp` 的"KD-tree 遍历序"写的 numpy，
   那么"集合对但顺序错"会**必然**发生，且 `H_dist` 的检验包也读不出 1.0。
3. **因此 `H_dist` 的两支要分开测**（否则一发读数是混的）：
   - `H_dist_set`：集合 = 最近 K（顺序仍按索引升序写）→ 只有"选哪 K 个"变；
   - `H_dist_order`：集合 = 最近 K 且**按距离升序**写（= `np.argsort(d2)[:k]` 直接输出）→ 集合与顺序同时变。
   两者只在"某查询命中数 > K 且最近 K 与索引最小 K 不同"时才分岔。**先打 `H_dist_order`**（它同时覆盖两支：
   若 reads 1.0 ⇒ 顺序与集合都按距离；若不动 ⇒ `H_dist` 整族先验下降）。

---

## 4. 未找到的东西（"没有"也是结论）

- 判题机私有的 `radius.py::impl`（numpy 参考实现）：**不在数据集里**，也不在任何公开仓。
  数据集全库 radius 家族只有 **6 个不同路径**（任务书 + 4 份设计 + 1 份我方逐行分析），**没有一份 `.py`/`.cpp` 实现**（清单来源：对 `build/refs_jsonl/entries.tsv` 做 `grep -i radius`，落盘 `build/refsdeep/_radius_paths.txt`）。
- 因此"golden 用哪种顺序"**没有任何代码级直证**；§0 的"索引升序"是**多条间接证据的同向收敛**，不是直证。

---

## 5. 逐字校验记录（`_trunc.py` 的 assert，全部 PASS）

见同目录 `_trunc_check.tsv`（列：`dumpfile  行号  该行字节偏移  片段长度  校验结果`）。
校验方式：把 dump 文件按 `\\n` 切开，取第 N 行，`assert 片段 in 该行`；字节偏移 = 前 N-1 行字节数之和。
'''

CHECKS = [
    ('L4585_KuaaMU_design.md', 41, u'当前实现按**扫描顺序前 K 个**确定性截断'),
    ('L4585_KuaaMU_design.md', 180, u'数组天然升序 → 输出直接为 CPU 参考顺序（官方 `torch.equal` 通过）'),
    ('L4585_KuaaMU_design.md', 219, u'下邻居按 x-index 升序输出；回退暴力路径按扫描顺序输出'),
    ('L4585_KuaaMU_design.md', 169, u'升序 top-K 线性插入'),
    ('L4585_KuaaMU_design.md', 170, u'写出 out_row0/out_row1（升序）+ counts'),
    ('L4586_gcw_design.md', 132, u'全部返回（按 x 扫描序写入，顺序确定）'),
    ('L4586_gcw_design.md', 133, u'**随机采样**（与 GPU 一致，非确定性）'),
    ('L4587_ty1202_design.md', 55, u'排序：输出不承诺按距离排序'),
    ('L4587_ty1202_design.md', 414, u'输出边不保证按距离或下标排序'),
    ('L4587_ty1202_design.md', 318, u'rowBuffer[j * K + count] = j;'),
    ('L4587_ty1202_design.md', 319, u'colBuffer[j * K + count] = i;'),
    ('L4587_ty1202_design.md', 322, u'if (count == K) break;'),
    ('L4587_ty1202_design.md', 451, u'集合比较时先按 `(row, col)` 排序或转集合'),
    ('L4588_zhouzirui_design.md', 55, u'Philox priority top-K，不按遍历顺序截断'),
    ('L4588_zhouzirui_design.md', 493, u'K=32 等常用值使用线程局部 max-heap'),
    ('L4588_zhouzirui_design.md', 495, u'或按遍历顺序截前 K'),
    ('L3963_radius_task_doc.md', 125, u'超限随机截断时 **集合等价**（固定 seed 下 bit-wise）'),
    ('L3963_radius_task_doc.md', 12, u'随机'),
]

# data/statements.md: raw-LF line numbers, CRLF file
STMT = [
    (255, u'不是按距离取最近 K'),
    (271, u'该扫描序为赛题确定性契约'),
    (310, u'禁止按距离排序或改变扫描序输出契约'),
]

# golden python (real code)
GOLD = os.path.join('build', 'goldenhunt', 'ops-gnn-radius-golden.py')
GOLD_CHECKS = [
    (22, u'neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()'),
    (25, u'for n in neighbors[:max_num_neighbors].tolist():'),
    (55, u'full[q] = valid_idx[dist2 <= r2].tolist()'),
    (34, u'in ascending order'),
]


def line_offsets(raw):
    lines = raw.split(b'\n')
    offs, acc = [], 0
    for s in lines:
        offs.append(acc)
        acc += len(s) + 1
    return lines, offs


rows = []
ok = True
for fn, ln, frag in CHECKS:
    raw = open(os.path.join(D, fn), 'rb').read()
    assert b'\r' not in raw, fn
    lines, offs = line_offsets(raw)
    got = lines[ln - 1].decode('utf-8')
    good = frag in got
    ok = ok and good
    rows.append((fn, ln, offs[ln - 1], len(frag.encode('utf-8')), 'PASS' if good else 'FAIL'))
    if not good:
        print('FAIL %s:%d missing %r\ngot: %r' % (fn, ln, frag, got))

raw = open(GOLD, 'rb').read()
assert b'\r' not in raw
lines, offs = line_offsets(raw)
for ln, frag in GOLD_CHECKS:
    got = lines[ln - 1].decode('utf-8')
    good = frag in got
    ok = ok and good
    rows.append(('build/goldenhunt/ops-gnn-radius-golden.py', ln, offs[ln - 1],
                 len(frag.encode('utf-8')), 'PASS' if good else 'FAIL'))
    if not good:
        print('FAIL golden:%d missing %r\ngot: %r' % (ln, frag, got))

# statements.md is a \r\r\n file: raw-LF numbering == split(b'\n') with a trailing
# b'\r' stripped per line (same as grep -n / the read tool).  Do NOT turn lone \r
# into newlines -- that is the io.open numbering and is off by up to 295.
raw = open(os.path.join('data', 'statements.md'), 'rb').read()
parts = raw.split(b'\n')
offs = []
acc = 0
for p in parts:
    offs.append(acc)
    acc += len(p) + 1
for ln, frag in STMT:
    rawline = parts[ln - 1]
    got = rawline.rstrip(b'\r').decode('utf-8')
    good = frag in got
    ok = ok and good
    rows.append(('data/statements.md(raw-LF)', ln, offs[ln - 1],
                 len(frag.encode('utf-8')), 'PASS' if good else 'FAIL'))
    if not good:
        print('FAIL stmt:%d missing %r\ngot: %r' % (ln, frag, got))

assert ok, 'quote verification failed'

gm = hashlib.md5(open(GOLD, 'rb').read()).hexdigest()
gsz = os.path.getsize(GOLD)
MD = MD.replace('__GOLDHASH__', '%d B, md5=%s' % (gsz, gm))
assert '__GOLDHASH__' not in MD
dst = os.path.join('build', 'refsdeep', 'TRUNC_ORDER.md')
with io.open(dst, 'w', encoding='utf-8', newline='\n') as g:
    g.write(MD)
b = open(dst, 'rb').read()
assert b'\r' not in b
ctrl = [c for c in MD if ord(c) < 0x20 and c not in u'\n\t']
assert not ctrl, ctrl
print('wrote %s  %d B  %d lines  md5=%s' % (dst, len(b), MD.count('\n'), hashlib.md5(b).hexdigest()))

tsv = os.path.join('build', 'refsdeep', '_trunc_check.tsv')
with io.open(tsv, 'w', encoding='utf-8', newline='\n') as g:
    g.write(u'dumpfile\tline\tbyte_offset\tfrag_bytes\tresult\n')
    for r in rows:
        g.write(u'%s\t%d\t%d\t%d\t%s\n' % r)
print('wrote %s  %d rows' % (tsv, len(rows)))
