# -*- coding: utf-8 -*-
"""[v784-utable32] 只把 **fp32** grid 臂的 1024 项偏移表向量化（fp16 臂原样，v783 实测它变慢 28%）。

血统 `v780-cellsfill`（真机 verify PASS）。唯一变量 = `RadiusVecGateScan` 的
`for (e<VEC_CH) idx.SetValue(e, e*(DD*4));`（VEC_CH=1024，每核固定成本）换成
8 次种子写 + 7 次 int32 `Adds` 倍增 + 1 次 `Muls`。表内容逐项相同。

依据：`v781-probe-{muls32,adds32,cast32}` 三发真机 `mismatches=0/768000` ⇒ int32 向量算术可用
（AGENTS §0.5「造表向量化 4/4 RE」是坏仪器 `driver27` 的假读数）；
真机 A/B（`ab24_c1_fp32_447_75_32_0.126`，100 reps）：整包两臂都改 17.08 -> 16.18（−5.3%），
但 fp16 臂同时 +28% ⇒ 本包只留 fp32 臂。

用法: python -X utf8 -B build/cloud24_mk784.py
"""
import hashlib
import pathlib
import shutil

BASE = "v780-cellsfill"
NEW = "v784-utable32"

A_TAB = """    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
"""

S_TAB = """    // ===== [v784 · 本包唯一变量] fp32 臂偏移表向量化 =====
    //   原来 VEC_CH(=1024) 次标量 `SetValue`（每核固定成本）⇒ 8 次种子写 + 7 次倍增 + 1 次 Muls，内容逐项相同。
    //   fp16 臂（`RadiusVecGateScanHalf`）**原样不动**：v783 同时改两臂时 fp16 档真机 +28% 慢。
    {
        LocalTensor<int32_t> ixI = idx.ReinterpretCast<int32_t>();
        for (uint32_t j = 0u; j < 8u; ++j) { ixI.SetValue(j, (int32_t)j); }
        PipeBarrier<PIPE_V>();
        for (uint32_t span = 8u; span < (uint32_t)VEC_CH; span *= 2u) {
            Adds(ixI[span], ixI, (int32_t)span, (int32_t)span);
            PipeBarrier<PIPE_V>();
        }
        Muls(ixI, ixI, (int32_t)(DD * 4), (int32_t)VEC_CH);
        PipeBarrier<PIPE_ALL>();
    }

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
"""


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    n = text.count(A_TAB)
    assert n == 1, f"锚点命中 {n} 次"
    text = text.replace(A_TAB, S_TAB, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：只把 **fp32** grid 臂 `RadiusVecGateScan` 的 1024 项块内字节偏移表改成 int32 向量倍增"
        f"（8 次种子写 + 7 次 `Adds` + 1 次 `Muls`，表内容逐项相同）；**fp16 臂 `RadiusVecGateScanHalf` 原样保留**。\n"
        f"- 为什么砍掉 fp16 半边：v783 同时改两臂时真机 `ab24_c1_fp32_447_75_32_0.126` 17.08 → 16.18（−5.3%），"
        f"但 `ab24_c7_fp16_447_75_32_0.126` 17.84 → 22.88（**+28%**）⇒ net 负，不能发。\n"
        f"- 前置事实：`v781-probe-{{muls32,adds32,cast32}}` 三发真机 `mismatches=0/768000` ⇒ int32 向量算术可用"
        f"（AGENTS §0.5「造表向量化 4/4 RE」是 `driver27` 假读数）。\n"
        f"- 预期：c1（fp32, m=75）−5%，c2（fp32, m=20）−5%；c7/c8（fp16）必须不动；ms 三格为零（cells 臂不进此路）。\n"
        f"- 预登记判据：判题机 c1 **< 8.3 µs** 或 c2 **< 7.0 µs** 才算赢；c7/c8 劣化 > 3% 视为税。\n"
        f"- 未发（等真机 A/B）。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
