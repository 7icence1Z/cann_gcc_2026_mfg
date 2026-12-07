# -*- coding: utf-8 -*-
"""mk470.py -- port `RadiusUballScan` (v392, 第 178 炮, c2 -22 %) onto the
v467 record bloodline as a *gated* fast path.

Single variable: the two dispatch lines inside `RadiusRunRange`.  The ported
function is copied **verbatim and by brace-matching** from
`ops/radius/v392-uballfast/op_kernel/radius.cpp`, so no line of it is retyped.
It self-declares `if (n > NB) return false;` -> for every shape it cannot take,
execution falls through to exactly the v467 code path (constructive no-op).

Run:  python -X utf8 -B build\\mk470.py
"""
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v467-c3row0vec')
UBF = os.path.join(ROOT, 'ops', 'radius', 'v392-uballfast')
DST = os.path.join(ROOT, 'ops', 'radius', 'v470-uball')
REL = os.path.join('op_kernel', 'radius.cpp')

IMPL_ANCHOR = (
    "template <int DD, bool FP16>\n"
    "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
)
CALL32 = "            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
CALL16 = "            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
NEW32 = ("            // [v470] 唯一变量：整包常驻 UB + 256 点段内早退（v392 第 178 炮，c2 读数 12.520us）。\n"
         "            //   n > NB(2048) 时函数自己 return false ⇒ 下一行基线路径照旧接管（构造性 no-op）。\n"
         "            if (RadiusUballScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n")
NEW16 = ("            // [v470] fp16 同一条新路（n > NB 同样自动回退）\n"
         "            if (RadiusUballScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n")

NOTES = u"""# v470-uball —— 把 v392 的 `RadiusUballScan` 重新挂到现血统上（唯一“已证明但没并包”的 +0.88）

> **血统**：`ops/radius/v467-c3row0vec`（**当前纪录 23.47**），内核 md5 `DBA9BEE71B05E3D242FEE848CB0C8163`。
> 由 `build/mk470.py` 生成：`RadiusUballScan` 函数**逐字节**从 `ops/radius/v392-uballfast` 拷入
> （括号匹配抽取，206 行，一个字都不重打），唯一变量 = `RadiusRunRange` 里新增 2 行派发。
> **sid：未发。**

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` 的 `RadiusRunRange<DD,FP16>`：

```
   if (a.n >= 256) {
+      if (RadiusUballScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }   // fp32 臂
       if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```
fp16 臂同样一行（`<DD, true>`）。函数体本身是**已有真机 8/8 证据**的旧代码搬过来的。

## 2. 为什么是它（台账挖掘的直接结论）

`build/research/mining/REPORT.md` §4 把 218 炮逐格排了序，唯一的「已证明、可归因、却从没并包」的
真台阶是 **第 178 炮 `v392-uballfast` 的 c2 = 12.520 µs（−22 %，折算 +0.88 均分）**。
它的机制从没 rebase 到 v421/v431/v464/v467 这条血统上（那条血统的 c2 一路是 14–16 µs）。
`RadiusUballScan` 只在 `n <= NB(2048)` 时接管，而 c2 的 `n` 落在该区间 ⇒ 其余 7 格构造性 no-op。

## 3. 预期增益 `[UNVERIFIED]`

- 目标格 c2：14.9 → ~12.5 µs ⇒ 该格衍生分 +0.9~+1.0 ⇒ **均分 +0.10~+0.13**……
  **等等，先看这条**：第 178 炮那一发是「相对它自己的基线」读到的 −22 %，而 c2 在 v467 上已是 15.040 µs
  （历史最好 12.520 是老血统的读数）。若机制可搬运，c2 应回到 ~12.5 ⇒ c2 衍生分 25.76 → 29.4，
  **均分 +0.46**；叠上函数体自带的 UB 常驻可能让 c1/c7（`n<=2048` 不成立）零影响。
- **判据**：8 格全 Pass 且 c2 ≤ 13.5 µs ⇒ 机制成立、保留；c2 ≥ 14.5 µs ⇒ 搬运失败（老血统的收益来自
  当时别的因素），本线关闭；任何 WA/RE ⇒ 老函数与现血统的写端契约不兼容（重点怀疑 `RadiusPut` 在
  v464 之后被 burst 写端替换过），立即回滚。

## 4. 风险

1. 老函数用的是 v392 时代的 UB 槽（`oIX`/`oRAW`/`oQ*`）。v464 之后**只追加**了 `oW0/oW1`（在 `wEnd` 之后）
   ⇒ 老槽偏移应当没变，但**这一点没有本地仪器能证明**（`_suite_vec` 只看语义，不看偏移预算）。
2. `GrdChunk<DD>::NB` / `GRID_QMAX` 等编译期常量在两代里应当同值。
3. v465/v467 改过 `RadiusGridScan` 内部的写端；`RadiusUballScan` 走的是它自己的 `RadiusPut` ⇒
   两套写端并存，槽位归属仍按 `Process()` 的区间划分，理论上无冲突。

## 5. 本地门禁

`python -X utf8 -B build\\_suite_vec.py v470-uball` —— 结果见下方（A 列无 `RADIUS_HAVE_VEC`、
B 列向量臂，29 例逐字节对拍）。填表在发炮前完成。

| 门禁 | 结果 |
|---|---|
| `_suite_vec.py` | 待填 |
"""


def die(m):
    sys.stderr.write('FAIL: %s\n' % m)
    raise SystemExit(2)


def read_text(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write_text(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(t)


def extract(name_start_line_hint, src_lines):
    """Brace-match the function that starts at the given 0-based hint line."""
    i = name_start_line_hint
    while i < len(src_lines) and 'RadiusUballScan' not in src_lines[i]:
        i += 1
    if i >= len(src_lines):
        die('RadiusUballScan 定义找不到')
    start = i
    depth = 0
    began = False
    end = None
    for j in range(start, len(src_lines)):
        for ch in src_lines[j]:
            if ch == '{':
                depth += 1
                began = True
            elif ch == '}':
                depth -= 1
                if began and depth == 0:
                    end = j
                    break
        if end is not None:
            break
    if end is None:
        die('RadiusUballScan 括号不闭合')
    # include the two-line signature above the `{`-line if the hint line is the signature
    while start > 0 and src_lines[start - 1].strip().startswith('__aicore__') is False and \
            src_lines[start - 1].strip().endswith(',') is False:
        break
    return start, end, '\n'.join(src_lines[start:end + 1])


def main():
    ubf = read_text(os.path.join(UBF, REL)).split('\n')
    s, e, func = extract(1240, ubf)
    if 'RadiusUballScan' not in func.split('\n')[0]:
        # the signature spans two lines; walk up until the line starting with `__aicore__`
        while s > 0 and not ubf[s].lstrip().startswith('__aicore__'):
            s -= 1
        func = '\n'.join(ubf[s:e + 1])
    # the template header lives on the line above `__aicore__` -- it MUST come along,
    # otherwise DD/FP16 are undeclared inside the body (caught by _suite_vec compile).
    if s > 0 and ubf[s - 1].lstrip().startswith('template'):
        s -= 1
        func = ubf[s] + '\n' + func
    print('[check] 函数头：%s' % ubf[s].strip())
    print('[check] 抽到函数行 %d..%d（%d 行）' % (s + 1, e + 1, e - s + 1))
    for k in ('if (n > NB) { return false; }', 'RadiusPut', 'RadiusDist2'):
        if k not in func:
            die('抽到的函数里缺少关键语句：%s' % k)

    src = read_text(os.path.join(SRC, REL))
    n_impl = src.count(IMPL_ANCHOR)
    n32 = src.count(CALL32)
    n16 = src.count(CALL16)
    print('[check] 锚点：impl=%d call32=%d call16=%d' % (n_impl, n32, n16))
    if (n_impl, n32, n16) != (1, 1, 1):
        die('锚点数量不对，先核对基线换代')
    if 'RadiusUballScan' in src:
        die('基线里已经有 RadiusUballScan，说明这条血统没丢它')

    new = src.replace(IMPL_ANCHOR,
                      "// [v470] 下面这段函数体只在向量臂存在（它依赖 NRC_GM_PLANE / GRID_FAR 等\n"
                      "//   都定义在 `#ifdef RADIUS_HAVE_VEC` 区域内），故整段自包一层同宏守卫；\n"
                      "//   2 处调用点本来就在同一守卫内 ⇒ A 列（无向量臂）连编译都不需要它。\n"
                      "#ifdef RADIUS_HAVE_VEC\n" + func + "\n#endif  // RADIUS_HAVE_VEC (v470 ported RadiusUballScan)\n\n"
                      + IMPL_ANCHOR, 1)
    new = new.replace(CALL32, NEW32 + CALL32, 1)
    new = new.replace(CALL16, NEW16 + CALL16, 1)
    if new.count('RadiusUballScan<DD,') != 2:   # 只数派发调用处
        die('派发调用处数不对（应恰好 2）')

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    write_text(os.path.join(DST, REL), new)
    write_text(os.path.join(DST, 'NOTES.md'), NOTES)

    import hashlib
    print('[ok] 生成 %s' % DST)
    print('     基线 md5 %s' % hashlib.md5(read_text(os.path.join(SRC, REL)).encode('utf-8')).hexdigest().upper())
    print('     内核 md5 %s' % hashlib.md5(new.encode('utf-8')).hexdigest().upper())
    print('     内核 %d B -> %d B' % (len(read_text(os.path.join(SRC, REL))), len(new)))


if __name__ == '__main__':
    main()
