# -*- coding: utf-8 -*-
"""建 v385-onekey：把两 dtype 编译 key 合成一个（唯一变量），供 devlab 编译/派发/冷热 A/B。"""
import io
import os
import shutil

REPO = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(REPO, 'ops', 'radius', 'v373-ntab')
DST = os.path.join(REPO, 'ops', 'radius', 'v385-onekey')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ('_out', 'build'):
    p = os.path.join(DST, junk)
    if os.path.isdir(p):
        shutil.rmtree(p)

# ---- 1. host: DT_X 恒为 DT_FLOAT ----
hp = os.path.join(DST, 'op_host', 'radius.cpp')
s = io.open(hp, encoding='utf-8', errors='replace').read()
old = '        uint32_t DT_X = static_cast<uint32_t>(dtype_x);'
new = ('        // [v385-onekey] 唯一变量：不论输入 dtype，一律用 float 的编译 key。\n'
       '        // DT_X 在内核里从未参与计算（Process 用 td_.isFp16），只决定选哪份实例。\n'
       '        (void)dtype_x;\n'
       '        uint32_t DT_X = static_cast<uint32_t>(ge::DT_FLOAT);')
assert old in s
io.open(hp, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new, 1))

# ---- 2. kernel: SEL 只留 float ----
kp = os.path.join(DST, 'op_kernel', 'tiling_key_radius.h')
s = io.open(kp, encoding='utf-8', errors='replace').read()
old = '        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),'
new = ('        // [v385-onekey] 只枚举一个 key ⇒ 只编一份实例（DECL 保持双 dtype 不动）。\n'
       '        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT),')
assert old in s
io.open(kp, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new, 1))

NOTES = u"""# v385-onekey · 只编一份 dtype 实例（T1 的 M1）

> 来源：`handoff/gpt/report/Radius_发射代价研究.md` 动作 1。基线 = `v373-ntab`（第 161 炮，8/8，md5 `7CB9B829557423C8F0D011D845853ACA`）。

## 1. 唯一变量（两处，同一机制）

| 文件 | 位置 | 改动 |
|---|---|---|
| `op_host/radius.cpp` | `TilingFunc` L43 | `static_cast<uint32_t>(dtype_x)` → `static_cast<uint32_t>(ge::DT_FLOAT)` |
| `op_kernel/tiling_key_radius.h` | `ASCENDC_TPL_SEL` L12 | `C_DT_FLOAT, C_DT_FLOAT16` → `C_DT_FLOAT` |

`ASCENDC_TPL_ARGS_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16)` **保持不动**（声明域不变，只改枚举/实建集）。
内核源码、`DT_X` 模板参数、`KernelRadius<DT_X> op;`、tiling ABI、workspace、blockDim、`KERNEL_TASK_TYPE_DEFAULT` **一字未动**。

## 2. 语义为什么不变

`radius.cpp` 里 `DT_X` 只出现在 `template<class DT_X>` 与 `KernelRadius<DT_X> op;`，**类体内 0 次使用**
⇒ 两个实例的机器码逐字节相同（这是本案的前提，也是它唯一的赌注：只赌"少一份实例"的**装载**代价）。
真正决定 fp16 行为的是 tiling 里的 `isFp16`，与编译 key 无关。

## 3. 三处未验证（**必须先在 devlab 过，再谈发炮**）

1. `bisheng` 能否 `rc=0`：SEL 少枚举一个 dtype，构建期是否要求枚举覆盖 `DECL` 全域。
2. **fp16 派发**：OpDef 仍声明双 dtype，而 host 对 fp16 输入也送 `DT_FLOAT` 的 key
   ⇒ 框架是否校验"输入 dtype × 选中 key 的 dtype 绑定"。**这是最可能炸的一处。**
3. 冷装载是否真按实例收费（我们至今 0 个冷路径读数）。

## 4. 判据

- 0 发预筛（devlab）：A=`v373-ntab` / B=本包，同一锁、同 shape `m=33 n=1024 D=3 K=64`，fp32 与 fp16 各一组；
  每轮记"新进程首发"与"预热后 median"，五轮交错，`D=(A首−B首)−(A热−B热)`。
- **发炮线**：`D` 五轮同号且最小 `D ≥ 0.7 µs`（≈均分 +0.5），且热差在 ±1 µs 内 ⇒ 发 **1 发（只发 B，不发 A）**。
- 编译失败 / fp16 派发失败 / `D` 异号 ⇒ **不发**，T1 线当日作废。
"""
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)

print('built', DST)
for r, ds, fs in os.walk(DST):
    for f in sorted(fs):
        p = os.path.join(r, f)
        print('%8d  %s' % (os.path.getsize(p), os.path.relpath(p, DST)))
