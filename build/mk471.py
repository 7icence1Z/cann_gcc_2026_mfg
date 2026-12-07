# -*- coding: utf-8 -*-
"""mk471.py -- ENTRY PROBE on the record bloodline.

Single variable: a bare `return;` inserted right after the framework tiling read.
The kernel then writes nothing -> expected verdict = Wrong Answer on case 1,
which is exactly what we want: the platform returns **case 1's time**, i.e. the
*judge-machine* price of launch + block dispatch + tiling DMA + `op.Init` with
zero scan work.

Run: python -X utf8 -B build\\mk471.py
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v467-c3row0vec')
DST = os.path.join(ROOT, 'ops', 'radius', 'v471-earprobe')
REL = os.path.join('op_kernel', 'radius.cpp')

OLD = '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n'
NEW = (
    '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n'
    '    // [v471] 唯一变量：入口探针。读 tiling 之后**立刻**返回，不做任何扫描/写入。\n'
    '    //   预期判定 = 用例 1 Wrong Answer（输出缓冲未写）⇒ 平台按契约只回传用例 1 的 µs，\n'
    '    //   那个数就是判题机上「launch + block 派发 + tiling DMA + Init」的价格（零扫描活）。\n'
    '    //   读法：c1 ≈ 3.6~5.5 µs ⇒ 入口便宜，c1 的 19 µs 里 14 µs 是真活（入口线关闭）；\n'
    '    //        c1 ≥ 12 µs  ⇒ 空核在判题机上就要 12 µs，榜首 7.087 < 空核 ⇒ +3~5 均分确认存在。\n'
    '    if (tiling_data.m == 0u) { return; }   // 恒假：只为让 tiling_data 有消费者，别被优化掉\n'
    '    return;\n'
)

NOTES = u"""# v471-earprobe —— 给「入口 13 µs」在**判题机上**定价（故意 WA 的仪器炮）

> **血统**：`ops/radius/v467-c3row0vec`（当前纪录 23.47）。本包由其**逐字节**复制 +
> 一处插入（`build/mk471.py` 生成）。**sid：未发。**

## 1. 唯一变量

`op_kernel/radius.cpp` 的 kernel 入口，`GET_TILING_DATA_WITH_STRUCT(...)` 之后立刻 `return;`：

```
     REGISTER_TILING_DEFAULT(RadiusTilingData);
     GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
+    if (tiling_data.m == 0u) { return; }   // 恒假，只为保活
+    return;
     KernelRadius<DT_X> op;
     op.Init(x, y, ptr_x, ptr_y, out); op.SetTiling(tiling_data); op.Process();
```

`if (tiling_data.m == 0u)` 是**保活**用的：直接 `return;` 可能让编译器把整段 tiling 读当死代码删掉，
那测出来的就不是"launch + tiling DMA"而是"launch"。这句恒假分支给 `tiling_data` 一个消费者，
自身不改变控制流（`m ≥ 1` 恒成立，契约 L267/L271）。

## 2. 预期判定与读数（`[UNVERIFIED]`，形态是构造性的）

- 输出缓冲未写 ⇒ 用例 1 **Wrong Answer**（概率 ~1）。
- 按平台契约：首败之后不再回传各格时间，**只回传用例 1 的 µs** ⇒ 我们拿到**恰好一个数**。
- 那个数 = `launch + block 派发 + tiling DMA + Init`，**零扫描、零写入**。

## 3. 为什么值一发额度（这是全项目最大一笔钱的判决书）

现有信念：`v177` 空核 **13.283 µs**（那是 devlab 读数）、平台地板 3.6–4.1 µs、
榜首 c1 **7.087 µs < 我们的空核** ⇒ "入口有 +3~5 均分空间"，且 200+ 发没推动过。

| 读数 | 判决 | 后续动作 |
|---|---|---|
| c1 ≈ 3.6–5.5 µs | **入口理论在判题机上关闭**：c1 的 19 µs 里 14 µs 是真活 ⇒ 不再碰入口 | 停止 task-type / tiling / noinline 全部入口方向，改攻 c1 的真实工作量 |
| c1 ≈ 12–15 µs | **空核在判题机上就要 12+ µs** ⇒ +3~5 均分确认存在，值得为它烧掉剩余额度 | 逐个试内核形态（MIX / AIC 唤醒 / 更少 framework 调用） |
| c1 > 16 µs | 入口比 devlab 还贵（含框架唤醒固定税） | 同上，且说明 devlab 低估了入口 |

## 4. 代价与风险

- 一发额度，判定必定 WA —— **但 `score = max(over submissions)`，WA 不会拉低 23.47 的纪录**。
- 无 RE / 无 TLE 风险（什么都不做）。
- 唯一"白花"的情形：平台在 WA 时不回传任何时间（那么只损失一发）。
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


def main():
    src = read_text(os.path.join(SRC, REL))
    n = src.count(OLD)
    if n != 1:
        die('锚点命中 %d 次（应为 1），基线换代了先核对' % n)
    new = src.replace(OLD, NEW, 1)
    if new.count('\n    return;\n') != 1:
        die('插入后 `return;` 行数异常')
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    write_text(os.path.join(DST, REL), new)
    write_text(os.path.join(DST, 'NOTES.md'), NOTES)
    print('[ok] %s' % DST)
    print('     基线 md5 %s' % hashlib.md5(src.encode('utf-8')).hexdigest().upper())
    print('     内核 md5 %s' % hashlib.md5(new.encode('utf-8')).hexdigest().upper())
    print('     %d B -> %d B' % (len(src), len(new)))


if __name__ == '__main__':
    main()
