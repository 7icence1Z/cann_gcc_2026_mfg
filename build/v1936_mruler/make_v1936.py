# -*- coding: utf-8 -*-
"""v1936-mruler 生成器：整目录复制 v1923-dma-tiling，只在 host 追加一行 `tiling->spin = spin;`。

用法（仓库根目录）：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1936_mruler\\make_v1936.py

纪律（AGENTS.md §远端交接硬性规则 / 本炮任务书）：
  * 只读 `ops/radius/v1923-dma-tiling`，只写 `ops/radius/v1936-mruler`；目标已存在时默认拒绝（--force 只重写本包）
  * 二进制复制父包全部文件（父包已核 CR=0），不生成、不重排任何字节
  * 四个源文件里，三个 kernel 侧文件 md5 必须与父包**逐字节相同**
  * host 只允许 **+1 行**，且该行必须是 `tiling->spin = spin;`（带行尾注释）
  * 输出全部 UTF-8 + LF-only（断言 b'\\r' 计数 == 0）
"""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "ops" / "radius" / "v1923-dma-tiling"
DST = ROOT / "ops" / "radius" / "v1936-mruler"

# 父包冻结 md5（2026-11-28 本炮开工时实测；只做自检，不参与生成）
PAR_MD5 = {
    "op_kernel/radius.cpp": "A703FC4A5167EC9583992D0FE14CEFE8",
    "op_kernel/radius_tiling.h": "1036A15004028CF2B3069319C56A7618",
    "op_kernel/tiling_key_radius.h": "C34C69A6DDB6E9922249C51E8A2A1E88",
    "op_host/radius.cpp": "C281F275527B9B83538CD82513BFC720",
}
INSERT_AFTER = b"spin = mw;"
NEW_LINE = (b"    tiling->spin = spin;   // [v1936 \xc2\xb7 \xe5\x94\xaf\xe4\xb8\x80\xe5\x8f\x98\xe9\x87\x8f] "
            b"m \xe5\xb0\xba\xef\xbc\x88spin = min(24, m>>9)\xef\xbc\x89\xef\xbc\x9b"
            b"\xe7\xba\xaf\xe8\xaf\x8a\xe6\x96\xad\xe5\x8c\x85\xef\xbc\x8csid \xe6\x9c\xaa\xe5\x8f\x91"
            b"\xef\xbc\x8c\xe7\xbb\x9d\xe4\xb8\x8d\xe4\xbd\x9c\xe8\xae\xa1\xe5\x88\x86\xe5\x8c\x85")


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    force = "--force" in sys.argv[1:]
    if DST.exists() and any(DST.iterdir()) and not force:
        raise SystemExit("目标已存在：%s（确需重建请加 --force）" % DST)
    if not SRC.is_dir():
        raise SystemExit("血统包不存在：%s" % SRC)

    n = 0
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(SRC).as_posix()
        raw = p.read_bytes()
        assert b"\r" not in raw, "父包 %s 含 CRL/CR" % rel
        par = md5(raw)
        if rel in PAR_MD5:
            assert par == PAR_MD5[rel], "父包 %s md5 漂移：%s != %s" % (rel, par, PAR_MD5[rel])
        out = DST / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)
        n += 1
    print("[1] 复制父包文件 %d 个（二进制）" % n)

    host = DST / "op_host" / "radius.cpp"
    raw = host.read_bytes()
    lines = raw.split(b"\n")
    hit = [i for i, l in enumerate(lines) if l.strip() == INSERT_AFTER]
    assert len(hit) == 1, "`spin = mw;` 锚点数 = %d（应为 1）" % len(hit)
    i = hit[0]
    assert b"tiling->spin" not in raw, "父包 host 已含 tiling->spin，锚点不成立"
    lines.insert(i + 1, NEW_LINE)
    patched = b"\n".join(lines)
    assert b"\r" not in patched, "patched host 含 CR"
    assert patched.count(NEW_LINE) == 1 and raw.replace(b"\n", b"\n").count(NEW_LINE) == 0
    diff = patched.split(b"\n")
    assert diff[:i + 1] == raw.split(b"\n")[:i + 1], "插入点之前被改动"
    assert diff[i + 2:] == raw.split(b"\n")[i + 1:], "插入点之后被改动"
    assert len(diff) == len(raw.split(b"\n")) + 1, "净增行数 != 1"
    host.write_bytes(patched)
    print("[2] host 插入唯一一行（在原 L%d `spin = mw;` 之后）" % (i + 1))

    print("[3] md5 核对（父包 vs 本包）")
    for rel in sorted(PAR_MD5):
        a = md5((SRC / rel).read_bytes())
        b = md5((DST / rel).read_bytes())
        same = a == b
        print("    %-28s %s  %s  %s" % (rel, a, b, "SAME" if same else "CHANGED"))
        if rel.startswith("op_kernel/"):
            assert same, "kernel 侧文件必须逐字节相同：%s" % rel

    for p in sorted(DST.rglob("*")):
        if p.is_file():
            b = p.read_bytes()
            assert b"\r" not in b, "输出含 CR：%s" % p
    print("[4] 本包全部文件 CR 计数 = 0（LF-only）")
    print("OK  DST =", DST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
