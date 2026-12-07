# -*- coding: utf-8 -*-
"""Append FACTS.md section 14 (idempotent: refuses if header already present)."""
import io

ADD = """
# 14. 2026-11-25 14:0x：`ASCENDC_TPL_KERNEL_TYPE_SEL` 由「本地不可校验」升为「同平台实证」+ `v982`/`v983` 两包落地

## 14.1 一句话
`v970-tplkt` / `v983-kt` 里那行 `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)` 的**语法与存在性风险已基本消除**（有同平台真实提交逐字作证）；
**未消除的只剩「它到底省不省时间」**，那是纯经验问题，只能发一炮。

## 14.2 逐字证据：`refs/others/` 是**同一平台**另一支队伍的真实提交
`refs/others/README.md` 自述：CANNJudge 平台上另一支队伍的 `linalg_pinv` 提交包，从平台 `custom_template` / 提交记录整包取回、原样归档。
其 `op_kernel/tiling_key_linalg_pinv.h`（两份镜像字节相同）：

| 事实 | 读数 |
|---|---|
| `ASCENDC_TPL_KERNEL_TYPE_SEL(...)` 出现 | **10 次** |
| 位置 | **全部**是 `ASCENDC_TPL_ARGS_SEL(...)` 的**最后一个参数**（`…, ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),)`） |
| 用过的类型常量 | `AIV_ONLY` / `MIX_AIV_1_0` / `MIX_AIC_1_2` **三种都有** |
| 一个 `ARGS_SEL` 生成多 key 时怎么标 | 同一个 `ARGS_SEL` 里的 `ASCENDC_TPL_BOOL_SEL(TAIL, 0, 1)` 生成 2 个 key，**共用一个 `KERNEL_TYPE_SEL`** ⇒ 我们那个「`DT_FLOAT, DT_FLOAT16` 双值 `DATATYPE_SEL` + 一个 `KERNEL_TYPE_SEL`」是**同构**写法 |
| 是否要给每个 key 单独写 | 不需要；且 §4(a) 那条「每个 key 必须被某个 `ARGS_SEL` 覆盖」我们已满足（只有一个 sel，覆盖全部 key） |

**host 侧不用改（别再去找）**：该包 host 只有 `ASCENDC_TPL_SEL_PARAM(context, DT_A, COMPACT, …)`，
**没有 kernel-type 参数**；与我们现在这行 `ASCENDC_TPL_SEL_PARAM(context, DT_X)` 完全同形。

## 14.3 同包还给了「混合下发真的会白起 AIC 核」的直接旁证
`refs/others/code/op_kernel/linalg_pinv.cpp` L180-184：

```
#if defined(TILING_KEY_VAR) && (TILING_KEY_VAR & PINV_KEY_WINDOW) && (TILING_KEY_VAR & PINV_KEY_CUBE)
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
#else
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
#endif
```

紧接着 L193 写 `if ASCEND_IS_AIC {return;}`。
⇒ 别人**必须给 AIC 写 early-return** 才能避免空转核跑进正文 ⇒ 与 §4(f) 官方「Cube 核没有计算指令，但仍产生核启动与初始化头开销」对得上。
（我们**不**照抄 `KERNEL_TASK_TYPE_DEFAULT`：`v950`/`v960` 已实测它在 Tiling 模板编程下是死门，零读数。）

## 14.4 `v982-tabpair = v981 ⊗ v887`：唯一被允许的复合，因为可证明正交

| 项 | 值 |
|---|---|
| kernel | **136 348 B**，md5 `0D4312D48AC29782C3A1D51BC3DD1B5A`，crc32 `8F5B9F82`，2244 行，CRLF 0 |
| δ | +2 137 B vs `v981`；+5 032 vs `v870`；+2 285 vs 在榜分 `v940-c2vec` |
| 拼法 | `build/stack981/make_v982.py`：以基线坐标做**上下文 patch**，断言两边 hunk **零重叠**，并做**双向拼接对称校验**（A 的 hunk 打到 B、B 的 hunk 打到 A，两份结果必须 byte-identical，否则拒写） |
| 门禁 | `_golden_cmp v870` **0/8**、cells **8/8**、vec **29/29**、seg **13/13**、`_prefire_check --parent=v981` **0 err/0 warn（+44/−8 行）**、`lint_aicore_cast` **0 处** |
| 两条机制 | A＝造表 float 向量化（只动 µs 四格 + c2）；B＝`RadiusCellExact` 双查询算术链交错（只动 c4/c5）。互斥臂、零共享状态 |
| `dist2` 落点静态核对 | `plane(d)=(16+8d)KiB`、`packed(d)=(40+16d)KiB`；**Exact 相只读 `packed(d)`，从不解引用 `plane(d)`**；行缓冲 `[16K,21504)`、`dist2=[21504,31232)`、`21504+2432·4=31232 < 40·1024` ⇒ 落在 24 KiB 死区，UB 末端不增 |
| 预期（`[UNVERIFIED]`） | A 中值 +1.7（+0.3~+3.2）、B 中值 +0.55（依赖延迟受限则 −17.5%×c4/c5；吞吐受限则 ≈0）⇒ **合计中值 +2.25** |

## 14.5 `v983-kt = v982` + `tiling_key` 那 1 行

kernel **逐字节 = v982（同 md5）**；`tiling_key_radius.h` 322 → **381 B（+59）**，crc32 `6A4CA301`；host / tiling 逐字节不变。
⇒ 两发读数能干净区分「交错」与「内核类型」，这是它必须单独发的**归因**理由（不是"混发更危险"——编译错对任何包都同样清零 8 格）。
`v983/NOTES.md` §2 预登记：省 0 / 0.3 / 1.0 / 1.6 µs 四档对应均分 +0 / +0.13 / +0.76 / +1.1（µs 四格同向）。

## 14.6 待发队列（**一律等用户逐发授权**）

1. `v982-tabpair`（首选，中值 +2.25）→ 2. `v983-kt`（+0~+2.5）。
`v981-tabfloatfix` 仍是 `v982` 的真子集 ⟹ 除非 `v982` 的 B 机制出事，不必单独发。
"""

HDR = "# 14. 2026-11-25 14:0x"
p = "FACTS.md"
s = io.open(p, encoding="utf-8", newline="").read()
if HDR in s:
    print("already present, refusing to append twice")
else:
    with io.open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(ADD)
    s = io.open(p, encoding="utf-8", newline="").read()
b = s.encode()
print("FACTS.md now %d B / %d lines  CRLF=%d  ctrl=%r"
      % (len(b), s.count("\n"), b.count(b"\r\n"),
         sorted({hex(ord(c)) for c in s if ord(c) < 32 and c not in "\n\t"})))
