"""用 mk817 生成 v819 探针包（故意不落盘），只减法：删掉 DataCopyPad + MTE3_V 同步。

探针目的：判题密度下「一次 UB→GM DataCopyPad + 同步」到底值多少 cycle。
  v819(不落盘) − v817(落盘) = 落盘成本
  v819(不落盘) − v810(基线标量存) = 标量存成本 − 向量修正成本
本轮**故意 WA**（要的是 µs，不是 Pass）。

用法：python -X utf8 -B build/cloud24_mk819.py
"""
import importlib.util
import pathlib

DMA_BLOCK = """                    {
                        GlobalTensor<int64_t> g0;
                        GlobalTensor<int64_t> g1;
                        g0.SetGlobalBuffer(p0);
                        g1.SetGlobalBuffer(p1);
                        DataCopyPad(g0, u.o0row, {1, (uint32_t)(nacc*8), 0, 0, 0});
                        DataCopyPad(g1, u.o1row, {1, (uint32_t)(nacc*8), 0, 0, 0});
                    }
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
"""
REPL = "                    // [v819 probe] 故意不落盘：只删 DataCopyPad + MTE3_V 同步\n"


def main():
    p = pathlib.Path("build/cloud24_mk817.py")
    spec = importlib.util.spec_from_file_location("mk817", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.HIT_FAST.count(DMA_BLOCK) == 1, m.HIT_FAST.count(DMA_BLOCK)
    m.NEW = "v819-nostore-probe"
    m.HIT_FAST = m.HIT_FAST.replace(DMA_BLOCK, REPL, 1)
    m.__doc__ = (
        '"""v819-nostore-probe —— 仪器探针：故意不落盘（要 µs，不要 Pass）\n\n'
        "唯一变量（相对 v817-f2i）：cells 臂最后一批、`count==0`、纯前缀行里，把\n"
        "`DataCopyPad(g0)` / `DataCopyPad(g1)` / `SetFlag+WaitFlag<MTE3_V>` **整段删掉**，\n"
        "其余（前缀探测、`Duplicate`/`Cast` 向量修正、`counts[p]=nacc`、`pending`）一字不动。\n"
        "⇒ 输出必然 WA（命中槽没人写），这是**故意的**：本包只买两个数：\n"
        "  ① v819 − v817 = 每查询一次 UB→GM `DataCopyPad` + `MTE3_V` 同步的实价；\n"
        "  ② v819 − v810 = 「40 次标量 GM 存」的实价 − 「向量修正」的实价。\n"
        "用法：python -X utf8 -B build/cloud24_mk819.py\n"
    )
    m.main()


if __name__ == "__main__":
    main()
