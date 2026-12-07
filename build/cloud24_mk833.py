"""过夜探针工厂：把 cells 臂的 644 µs 切成「查询分类 / 建候选 / 精确复核」三段。

P1 `v833-probe-notexact`：`RadiusCellExact` 直接 `return 1`（调用方继续 slab 循环，但精确复核一行都不做）
   ⇒ 读数 = 查询分类 + 建候选 + 收尾 ⇒ **精确复核 = 644 − P1**
P2 `v834-probe-nogroup`：`RadiusQueryCells` 里整段跳过 `RadiusCellGroup`
   ⇒ 读数 = 查询分类  ⇒ **建候选 = P1 − P2**

两支都**故意 WA**（要 µs 不要 Pass；平台会在 c4 之后把 c5-c8 全 Skipped）。
只改一处、只删不加，保证"读数差 = 被删的那段"。

用法：python -X utf8 -B build/cloud24_mk833.py [p1|p2|both]
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v810-rowdma2-nof2"

# P1：钉在 RadiusCellExact 的函数体第一行
P1_OLD = (
    "                                      int first, int nq, int used) {\n"
    "    const int al = (used+63)&~63;\n"
)
P1_NEW = (
    "                                      int first, int nq, int used) {\n"
    "    // ===== [v833 probe] 精确复核整段跳过（故意 WA，买 µs）；返回 1 让调用方继续 slab 循环 =====\n"
    "    (void)u; (void)epoch; (void)first; (void)nq; (void)used;\n"
    "    return 1;\n"
    "    const int al = (used+63)&~63;\n"
)

# P2：RadiusQueryCells 里对 RadiusCellGroup 的调用（含 chunk 循环）整段去掉
P2_OLD = (
    "                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);\n"
)
P2_NEW = "                // [v834 probe] 整段跳过建候选+精确复核（故意 WA），只留查询→格分类\n"


def build(name, pairs, note):
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{name}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    for old, new, tag in pairs:
        assert text.count(old) == 1, (name, tag, text.count(old))
        text = text.replace(old, new, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        f"""# {name}

**仪器探针，故意 WA**：要的是逐格 µs，不是 Pass。平台在 c4 WA 之后会把 c5-c8 全 `Skipped`（v819 已证）。

{note}

## 落盘指纹

- 血统：`{BASE}`（当前纪录，内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`）
- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成：`build/cloud24_mk833.py`；**未发**。
- 基准读数：`v810` 的 c4 = **659.090 µs**（同窗口），`v819`（去掉整段落盘）= **643.767 µs**。
- 判据：读数只当"被删段的实价"，不与纪录比分。
""", encoding="utf-8", newline="\n")
    print(f"{name} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("p1", "both"):
        build("v833-probe-notexact", [(P1_OLD, P1_NEW, "p1")],
              "唯一变量：`RadiusCellExact` 函数体第一行直接 `return 1`\n"
              "⇒ 保留：查询→格分类（`RadiusCellRows` 全部）、建候选（`RadiusCellGroup` 的 slab 循环 + 3 次 "
              "`GatherMask` + 哨兵填充 + 尾槽 `-1`）；去掉：每查询的向量复核 + 压实 + 写回。\n"
              "⇒ `精确复核 = 644 − 本包 c4`。")
    if which in ("p2", "both"):
        build("v834-probe-nogroup", [(P2_OLD, P2_NEW, "p2")],
              "唯一变量：`RadiusQueryCells` 里对 `RadiusCellGroup` 的那次调用整段跳过\n"
              "⇒ 保留：查询→格分类（`RadiusCellRows`）；去掉：建候选 + 精确复核 + 写回。\n"
              "⇒ `建候选 = P1 − 本包 c4`。")


if __name__ == "__main__":
    main()
