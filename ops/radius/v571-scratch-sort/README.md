# v571-scratch-sort

从零自写的 Ascend C radius 算子：**比较 → 1 bit/lane 掩码 → 位压缩(GatherMask) → 取扫描序前 K**。

- 算法与代价模型、8 格特化表、预测与风险：[`NOTES.md`](NOTES.md)
- 离线语义对拍：`python -B build/scratch_sort/verify571.py`
- 状态：`[UNVERIFIED]`，**未发炮、未上真机、未在 devlab 编译过**。

## 目录

```
CMakeLists.txt              # 逐字节复制自 v511-f2cast（接口层）
op_host/CMakeLists.txt      # 同上
op_kernel/CMakeLists.txt    # 同上
op_host/radius.cpp          # 新写：OpDef(4 入 1 出 out(2,M*K) i64, 3 属性) / InferShape / TilingFunc
op_kernel/radius_tiling.h   # 新写：前缀 ABI + 追加 gcap/chunk
op_kernel/radius.cpp        # 新写：[CORE-BEGIN]..[CORE-END] 只含 RadiusCoreArgs + RadiusRunRange<DD,FP16>
```

## 三个旋钮（host 现算，见 NOTES §3）

- `bn = min(m, GetCoreNumAiv())`
- `G = seg ? 1 : f(perCore)` —— 查询块宽，摊薄解交错的 `Gather`
- `L = f(perCore) clamped by roundUp64(n)` —— 点块宽，也是唯一一张偏移表的长度

## 编译期开关

`-DSS571_SCALAR_IXS`：把 `CreateVecIndex` 造的恒等 int32 表换成标量 `SetValue`。
**第一次上机建议打开它**（理由见 NOTES §6①）。
