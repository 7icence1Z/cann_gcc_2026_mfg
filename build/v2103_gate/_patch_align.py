# -*- coding: utf-8 -*-
"""一次性补丁：给 gate_v2103.py 的 build_driver() 加「驱动侧 out 基址 64 B 上取整」。"""
import io

P = 'build/v2103_gate/gate_v2103.py'
t = io.open(P, encoding='utf-8').read()
anchor = '    ] + PROBE12 + ['
assert t.count(anchor) == 1, t.count(anchor)

add = (
    '        # ===== [v2103] 驱动侧：把 out 基址上取整到 64 B =====\n'
    '        # 内核 L3733/L3734 有 o0/o1 的 64 B 对齐硬门（真机 DMA 要求）；而 std::vector<int64_t>\n'
    '        # 只保证 8/16 B ⇒ 某些 (m,k) 恰好拿到非 64 B 的堆块时，整格 40 核一致回退，\n'
    '        # 读出来就像「形状不支持」，实际是**夹具的分配运气**（v2103 首轮矩阵因此误判 4 例）。\n'
    '        ("std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);",\n'
    '         "std::vector<int64_t> out((size_t)(m * k * 2) + 16, (int64_t)-999);"),\n'
    '        ("    a.o0 = out.data();\\n    a.o1 = out.data() + (size_t)(m * k);",\n'
    '         "    int64_t *const outA = reinterpret_cast<int64_t *>("\\n'
    '         "        (reinterpret_cast<uintptr_t>(out.data()) + 63ull) & ~(uint64_t)63ull);\\n"\n'
    '         "    a.o0 = outA;\\n    a.o1 = outA + (size_t)(m * k);"),\n'
    '        ("if (out[(size_t)t] == -999)", "if (outA[(size_t)t] == -999)"),\n'
    '        ("if (out[(size_t)(m * k + t)] == -999)", "if (outA[(size_t)(m * k + t)] == -999)"),\n'
    '        ("std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);",\n'
    '         "std::fwrite(outA, sizeof(int64_t), (size_t)(m * k * 2), fp);"),\n'
)
t = t.replace(anchor, add + anchor, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched build_driver:', 'outA' in io.open(P, encoding='utf-8').read())
