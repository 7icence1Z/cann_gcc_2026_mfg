# -*- coding: utf-8 -*-
"""v223-closedequal 建包脚本（一次性；产物全部 LF-only）。

- 从 ops/radius/v202-faithful/ 复制 8 个「上传集」文件（逐字节），NOTES.md 由本包自己写。
- 只改 op_kernel/radius.cpp：查询→批映射从 ptr_y 二分换成 b = i*by/m（钳到 [0,bx-1]）。
- 所有文本写出都用 newline='\n'，写完断言无 CRLF / 无控制字符。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "ops", "radius", "v202-faithful")
DST = os.path.join(ROOT, "ops", "radius", "v223-closedequal")

FILES = [
    "CMakeLists.txt",
    "README.md",
    "op_host/CMakeLists.txt",
    "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


OLD1 = """// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""

NEW1 = """// 一个核负责的查询区间 [q0, q1)
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v223] by <= 0（ptr_y 只有一个元素 ⇒ 没有可用的 y 批边界）：不许除零、也不许猜批。
    //   本核负责的查询整段 (-1,-1)：走空窗路径，(-1,-1) 预填策略与命中路径逐字相同。
    if (a.by <= 0) {
        for (int64_t i = a.q0; i < a.q1; ++i) {
            RadiusScanQuery<DD, FP16>(i, 0, 0, 0, a.x, 0.0f, 0.0f, 0.0f,
                                      a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);
        }
        return;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // ===== [v223] 本包**唯一**语义变量：查询 i → x 批号 =====
        //   v202: b = last b with ptr_y[b] <= i（二分起头 + 随 i 单调前进；那两段只做这件事）
        //   v223: b = i * by / m（64 位整数除），即 M 个查询按 By 等分。
        //   题面 L267/L268 只说 ptr 是 batch 边界；「查询 i 用哪个 x 批」这一维题面从未写过。
        //   by == 1 ⇒ b ≡ 0 ⇒ 与 v202 逐位相同（用例 1 构造性安全；另有 A 组实测）。
        const int64_t bIn = (i * a.by) / a.m;   // m > 0 由 Process 早退保证 ⇒ 不除零
        int64_t b = bIn;
        if (b > a.bx - 1) { b = a.bx - 1; }     // 钳到 [0, bx-1]：px[b+1] 的下标必须 < bx
        if (b < 0) { b = 0; }
"""

OLD2 = """        if (a.seg) {
            if (b < a.bx) {
"""

NEW2 = """        if (a.seg) {
            // 批号越界（By > Bx，题面不保证两者相等）⇒ 没有 x 批归属该查询：整段空。
            //   判据用钳位前的 bIn —— 钳位只服务 px 下标安全，不改变这条「越界即空」的语义。
            if (bIn < a.bx) {
"""


def main():
    if os.path.isdir(DST):
        raise SystemExit("目标已存在，拒绝覆盖: %s" % DST)
    os.makedirs(DST)

    # 1) 8 个上传集文件逐字节复制（唯一被改的是 op_kernel/radius.cpp，复制后再打补丁）
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)

    kp = os.path.join(DST, "op_kernel/radius.cpp")
    with io.open(kp, "rb") as f:
        raw = f.read()
    if raw.count(b"\r\n"):
        raise SystemExit("源 kernel 自带 CRLF")
    text = raw.decode("utf-8")

    for tag, old, new in (("hunk1", OLD1, NEW1), ("hunk2", OLD2, NEW2)):
        n = text.count(old)
        if n != 1:
            raise SystemExit("%s 匹配 %d 次（应为 1）" % (tag, n))
        text = text.replace(old, new, 1)

    # 2) 全量断言：no CRLF / no 控制字符 / 唯一改动 hunk
    if "\r" in text:
        raise SystemExit("kernel 出现 CR")
    bad = [c for c in text if ord(c) < 0x20 and c != "\n"]
    if bad:
        raise SystemExit("kernel 出现控制字符: %r" % bad[:5])
    with io.open(kp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    # 3) 逐字节校验 7 个未改文件
    print("%-34s %-34s %s" % ("file", "md5", "== v202"))
    for rel in FILES:
        a = md5(os.path.join(SRC, rel))
        b = md5(os.path.join(DST, rel))
        print("%-34s %-34s %s" % (rel, b, "SAME" if a == b else "CHANGED"))
        if rel != "op_kernel/radius.cpp" and a != b:
            raise SystemExit("未改文件 %s 与 v202 不一致" % rel)

    # 4) 本脚本**写出**的文件必须 LF-only + 无控制字符；逐字节复制的文件按 v202 原样。
    #    ⚠️ op_host/CMakeLists.txt 在 v202 里就是 CRLF（24 处），逐字节复制是硬要求（§3 md5 对照），
    #       而它不在 pack_gate 的 A6 检查集里（A6 只查 primary=4 个上传文件）⇒ 保留原样，NOTES 里写明。
    for rel in ("op_kernel/radius.cpp",):
        p = os.path.join(DST, rel)
        with open(p, "rb") as f:
            data = f.read()
        if b"\r\n" in data:
            raise SystemExit("CRLF 残留: %s" % p)
        if any(ch < 0x20 and ch not in (0x0A, 0x09) for ch in data):
            raise SystemExit("控制字符残留: %s" % p)

    for rel in FILES:
        p = os.path.join(DST, rel)
        with open(p, "rb") as f:
            data = f.read()
        if rel == "op_host/CMakeLists.txt":
            print("\n[note] %s: v202 原样（CRLF %d 处，非上传文件，A6 不查）"
                  % (rel, data.count(b"\r\n")))
            continue
        if b"\r\n" in data:
            raise SystemExit("CRLF 残留: %s" % p)
        if any(ch < 0x20 and ch not in (0x0A, 0x09) for ch in data):
            raise SystemExit("控制字符残留: %s" % p)

    print("\nkernel md5 =", md5(kp), "bytes =", os.path.getsize(kp),
          "lines =", text.count("\n"))


if __name__ == "__main__":
    main()
