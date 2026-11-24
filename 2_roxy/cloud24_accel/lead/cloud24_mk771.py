"""Create ops/radius/v771-narrowbd40 from v735 with ONE host-side constant change.

v735 host: cap = wide_axis ? block_dim : 20   (narrow cells pinned to 20 AIV blocks)
v771 host: cap = wide_axis ? block_dim : 40   (narrow cells use up to 40 = 1 wave on
           the judge's 40-AIV 910B3; kernel source is byte-identical)

Why this is not the already-closed blockDim sweep: the 11-2x numbers behind the 20-cap
(v597/v599/v611) compared 20 against the *default* (~48) block count, and 48 blocks on a
40-AIV judge = two waves.  40 blocks is exactly one wave and was never measured.
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v735-qcells-ncby-n")
DST = pathlib.Path("2_roxy/cloud24_accel/v771-narrowbd40")

OLD = "        int32_t cap = wide_axis ? block_dim : 20;"
NEW = ("        // [v771] narrow cells: 40 (= one full wave on the judge's 40 AIV) instead of 20.\n"
       "        int32_t cap = wide_axis ? block_dim : 40;")


def main():
    if DST.exists():
        shutil.rmtree(DST)
    DST.mkdir(parents=True)
    for rel in ("op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
                "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"):
        (DST / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, DST / rel)
    host = DST / "op_host/radius.cpp"
    text = host.read_text(encoding="utf-8", newline="")
    assert text.count(OLD) == 1, text.count(OLD)
    host.write_text(text.replace(OLD, NEW), encoding="utf-8", newline="")
    for rel in ("op_kernel/radius.cpp", "op_host/radius.cpp"):
        b = (DST / rel).read_bytes()
        assert b.count(b"\r\n") == 0
        print(hashlib.md5(b).hexdigest().upper(), len(b), rel)
    notes = """# v771-narrowbd40

血统包 `v735-qcells-ncby-n`，内核逐字节相同（md5 `DEDA94B5A45279914314F687E144A922`，160736 B），
**只有 `op_host/radius.cpp` L149 一个常量变了**：`cap = wide_axis ? block_dim : 20` → `: 40`。
零体积税、零语义风险（内核没动，`_suite_vec` 29/29 与 v735 同）。

## 唯一变量

判题机 `block_dim = 40`（910B3 / 20 AIC）。窄格（`!wide_axis`：c1 m=75、c7 m=77）现在只用 **20** 个
AIV 块 ⇒ 每核 3.75~3.85 条查询。放到 40 块 ⇒ 每核 1.875 条，而每核固定 prep（v624-setfloor `+1.597 µs`，
判题机读数）**不变**。

## 为什么不是已闭的 blockDim 扫描

支撑 20 这条上限的旧读数是 v597/v599/v611（20 vs 默认 ≈48 块，c1 9.88）：48 块在 40 AIV 的判题机上是
**两波**，慢 1~2.2× 是"两波"的代价，不是"40 块"的代价。**40 块正好一波，从未被测过。**

## 预登记判据（预期值 + 依据 + 反证条件）

- 预期：c1 8.913 → 7.8~8.4 µs（`5.09 地板 + 1.60 prep + 0.63/查询 × 1.875`），c7 9.243 → 8.2~8.9。
  c2/c8 不动（`min(block_dim, m=20) = 20`），c3–c6 不动（wide_axis）。
- 反证条件：µs 四格里任何一格变慢 >3%，或 c2/c8 任何变化，即判负并回滚。
- 依据强度：`[UNVERIFIED]`（本机无 NPU）。设备侧先在千域云 910B2（48 AIV）上用自身宿主 A/B
  v735(20 块) vs v771(40 块)，同一 fixture 三密度各 40 rep，看 c1/c7 形状是否兑现。
"""
    (DST / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
    print("wrote", DST)


if __name__ == "__main__":
    main()
