"""生成两个 cells 臂的「成本分解探针」（**故意破坏语义**，只读 rc / median）：

  v742-probe-build   : 跳过精确复核（RadiusCellExact）＋跳过尾槽回填 ⇒ 只剩「建候选 + 入口 + prep」
  v743-probe-nostore : 保留精确复核，**删掉每命中的两次标量 GM 存**＋跳过尾槽回填 ⇒ 只剩建候选+复核

三者相减即得：refine = v743 − v742，store+tail = base(v735) − v743，build = v742。
血统 = v735（md5 见 NOTES），唯一改动点写进各自的 NOTES.md。
"""
import hashlib
import pathlib
import shutil

ROOT = pathlib.Path("ops/radius")
BASE = ROOT / "v735-qcells-ncby-n"

EXACT_CALL = "            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }\n"
EXACT_OFF = ("            //   [v742 探针] 精确复核整段关掉：只剩建候选，用来给 build 段定价\n"
             "            if (false && !RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }\n")

TAIL = ("    for (int q=0; q<nq; ++q) {\n"
        "        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;\n"
        "        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }\n"
        "    }\n")
TAIL_OFF = ("    //   [探针] 尾槽回填整段关掉（a.k 次标量 GM 存/查询，是 store 段的一部分）\n"
            "    for (int q=0; q<nq; ++q) {\n"
            "        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;\n"
            "        (void)slot;\n"
            "    }\n")

STORE = ("            a.o0[i*a.k+count] = i;\n"
         "            a.o1[i*a.k+count] = id;\n")
STORE_OFF = ("            //   [v743 探针] 两次标量 GM 存删掉（count 照旧推进 ⇒ 循环次数不变）\n")


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest().upper()


def make(dst_name, notes, patches):
    dst = ROOT / dst_name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    kp = dst / "op_kernel/radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    for old, new in patches:
        assert text.count(old) == 1, (dst_name, old[:60], text.count(old))
        text = text.replace(old, new)
    kp.write_bytes(text.encode("utf-8"))
    (dst / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
    return dst, md5(kp), kp.stat().st_size


COMMON = """# {name}

**血统**：`v735-qcells-ncby-n`（cells 臂内核，判题榜最高分包），唯一改动见下。
**性质：成本分解探针 —— 语义故意破坏，不许发炮。** 输出被改坏（`verify` 必 FAIL），
只读 `rc` 与 `median`，用来把 cells 臂的时间拆成几段。

## 唯一变量（逐行）

{uniq}

## 为什么这样做

判题机 c4/c5 的读数（v735 实发：c4 636.3 µs、c5 312.7 µs）里，各段占比一直没有实测。
按 §0 的题面契约，cells 臂每轮做四件事：① 建候选（对 tile 内所有查询的 AABB 扫全部 n 点 + `GatherMask` 打包）；
② 逐查询精确复核（`Adds/Mul/CompareScalar/GatherMask` 于候选列表）；③ 每命中两次标量 GM 存；
④ 尾槽回填 `-1`（每查询最多 `k` 次标量 GM 存）。**③④ 都是标量 GM 写，密度越高越贵**
（稠密时每查询 ~64 命中 ⇒ 128 次标量存）——这正是 2026-11-24 在千域云上量到的 dense/sparse = 1.66× 的来源假设。

## 预期与判据（预登记）

- `v742`（只剩建候选）：若 build 段主导（预期），它应显著小于 `v735`；差值 = refine+store+tail。
- `v743`（建候选+精确复核，无写）：与 `v742` 之差 = 精确复核的价钱。
- 由 `v735 − v743` 得标量写回（③+④）的价钱。
- **判据**：若三段里「标量写回」占 >30%，则下一步做「命中先攒 UB 再整段 `DataCopyPad`」；
  若「精确复核」占 >50%，则下一步做 query-tile 内层向量化（一次算多个查询）。
"""


def main():
    n1 = COMMON.format(
        name="v742-probe-build",
        uniq=("- `op_kernel/radius.cpp`：`RadiusQueryCells` 里 `RadiusCellExact` 调用加 `false &&` 前置（整段精确复核跳过）；\n"
              "- 同函数尾部 `for (j=counts; j<k; ++j) o0/o1=-1` 的循环体清空（尾槽回填也跳过）。\n"
              "⇒ 内核只做「建候选」，`out` 完全不写。"),
    )
    d1, m1, s1 = make("v742-probe-build", n1, [(EXACT_CALL, EXACT_OFF), (TAIL, TAIL_OFF)])

    n2 = COMMON.format(
        name="v743-probe-nostore",
        uniq=("- `op_kernel/radius.cpp`：`RadiusCellExact` 里删掉每个命中的两次标量 GM 存\n"
              "  `a.o0[i*a.k+count]=i; a.o1[i*a.k+count]=id;`（`count` 照旧自增，循环次数与分支完全不变）；\n"
              "- `RadiusQueryCells` 尾部尾槽回填循环体清空。\n"
              "⇒ 建候选 + 精确复核都在，只有标量写回被删。"),
    )
    d2, m2, s2 = make("v743-probe-nostore", n2, [(STORE, STORE_OFF), (TAIL, TAIL_OFF)])

    for d, m, s in ((d1, m1, s1), (d2, m2, s2)):
        print("%-24s md5 %s  %d B  (base v735 md5 %s)" % (d.name, m, s, md5(BASE / "op_kernel/radius.cpp")))


if __name__ == "__main__":
    main()
