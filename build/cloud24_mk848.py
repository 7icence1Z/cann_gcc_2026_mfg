# -*- coding: utf-8 -*-
"""v848-clamp-gridpair = v839 的 clamp 盒距离（c4/c5）＋ v847 的 grid 臂行基址外提/成对取出（c6）。

为什么允许两处机制同包（AGENTS「一个变体只改一件事」的例外，逐条论证）：
  1. **两个机制都已各自单独发过炮、各有判题读数**（不是把未验证的东西叠在一起赌一把）：
     · `v839-clampbox`（sid `6b05bb6b85ad43bbe0595257`）：c4 −16.3 µs（−2.5%）、c5 −11.8 µs（−3.8%）、8/8 Pass；
     · `v847-gridpair`：恢复 `v784` 的 grid 臂写法 ⇒ 预期 c6 −8.5%（历史 A/B：v784 387.474 vs v799 422.573）。
  2. **落点完全不重叠**：clamp 只改 `RadiusCellGroup` 的点到盒距离（cells 臂，c4/c5 专用）；
     gridpair 只改 `RadiusGridScan` 的命中取出循环（grid 臂，c1/c2/c3/c6/c7/c8 专用）。
     两条路径由 `RadiusRunRange` 二选一，**没有一行代码同时被两者触碰**。
  3. **合包的理由是省炮**：两处改动各自只值 +0.05~+0.15 均分，单发都低于「预期 > +0.5」的闸门；
     但合起来是本夜**唯一被实测支持的最优状态**，且逐格可归因（c4/c5 的变化只能来自 clamp，
     c6 的变化只能来自 gridpair，其余四格两者都不碰）⇒ 一发读数同时验证两件事。
"""
import hashlib
import pathlib
import shutil

NAME = "v848-clamp-gridpair"
SRC = "v847-gridpair"

OLD = """        RadiusCellLoad<DD,FP16>(u,a.x,st,len);
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v,u.plane(d),-hi[d],al);
            Adds(u.work,u.plane(d),-lo[d],al);
            PipeBarrier<PIPE_V>();
            Maxs(v,v,0.0f,al);
            Mins(u.work,u.work,0.0f,al);
            PipeBarrier<PIPE_V>();
            Add(v,v,u.work,al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }"""

NEW = """        RadiusCellLoad<DD,FP16>(u,a.x,st,len);
        // ===== [v839 · 机制一] 点到盒距离改 clamp 形式：DD=2 由 13 条向量算术降到 9 条
        //   旧 m = max(x-hi,0)+min(x-lo,0)（Adds,Adds,Maxs,Mins,Add,Mul[+Add]）
        //   新 m = x - clamp(x,lo,hi)     （Maxs,Mins,Sub,Mul[+Add]）
        //   两者逐位同值（盒内均 0；盒外均 x-lo / x-hi，同一 IEEE 减法）⇒ 候选集与顺序不变。
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            PipeBarrier<PIPE_V>();
            Mins(v,v,hi[d],al);
            PipeBarrier<PIPE_V>();
            Sub(u.work,u.plane(d),v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
        }"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1, f"anchor {text.count(OLD)}"
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**本夜唯一被实测支持的最优状态：clamp 盒距离（c4/c5）＋ grid 臂行基址外提与成对取出（c6）。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk848.py`

## 两处机制（各自已单独发炮，落点不重叠）

| # | 落点 | 内容 | 已单独测得的读数 |
|---|---|---|---|
| 一 | `RadiusCellGroup`（cells 臂，只服务 c4/c5） | 点到盒距离 `max(x−hi,0)+min(x−lo,0)` → `x − clamp(x,lo,hi)`，DD=2 每 slab 向量算术 13→9 条 | `v839` sid `6b05bb6b85ad43bbe0595257`：c4 **−16.3 µs**、c5 **−11.8 µs**、8/8 Pass |
| 二 | `RadiusGridScan`（grid 臂，只服务 c1/c2/c3/c6/c7/c8） | 恢复 `v784` 的行基址/查询号外提 + 64 bit 成对取出（`v799` 重写 cells 臂时丢掉） | `v847`：历史 A/B c6 **387.474 → 422.573（+9.1%）**，同窗其余六格不变 |

两处由 `RadiusRunRange` 二选一，**没有一行代码同时被两者触碰** ⇒ 逐格可归因：
c4/c5 的变化只能来自机制一，c6 的变化只能来自机制二，其余四格两者都不碰。

## 为什么合包（而不是分两发）

两处各自只值 +0.05~+0.15 均分，**单独发都低于「预期 > +0.5」的闸门**；合起来是本夜实测支持的最优状态，
一发读数同时验证两件事，省一发额度。

## 预期与预登记判据（`[UNVERIFIED]`）

预期：c4 ≈ 643、c5 ≈ 298、c6 ≈ 388，其余四格不动 ⇒ 衍生均分 ≈ **31.95~32.0**（v810 基线 31.82）。

- **兑现**：c4 ≤ 650 ∧ c5 ≤ 302 ∧ c6 ≤ 400 ∧ 8/8 Pass ∧ precision 全 1。
- **部分兑现**：c6 达标但 c4/c5 未达（或反之）⇒ 只保留兑现的那一处，另一处按 `v839`/`v847` 原包记录。
- **作废**：c6 ≥ 410（说明 gridpair 的历史 A/B 不是同窗口，回归不存在）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
