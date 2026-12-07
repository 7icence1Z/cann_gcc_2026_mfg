# -*- coding: utf-8 -*-
"""门禁侧注入仪器（包里已彻底删除）：B 列定义 RADIUS_C3_STREAM_STATS 才打印，A 列无此宏。"""
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

anchor = """            DataCopyPad(gO0[(uint32_t)((int64_t)qi * kk)], r64,
                        {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
    }
"""
stats = anchor + """#ifdef RADIUS_C3_STREAM_STATS
    fprintf(stderr, "[v2264] bid=%d/%d poolN=%d trunc=%d nq=%d nqMax=%d\\n",
           (int)a.bid, (int)bn, (int)poolN, (int)trunc, (int)nqTot, (int)nqMax);
#endif
"""

code = ("    _a4 = ('            DataCopyPad(gO0[(uint32_t)((int64_t)qi * kk)], r64,\\n'\n"
        "           '                        {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\\n'\n"
        "           '            SetFlag<HardEvent::MTE3_V>(0);\\n'\n"
        "           '            WaitFlag<HardEvent::MTE3_V>(0);\\n'\n"
        "           '        }\\n'\n"
        "           '    }\\n')\n"
        "    assert core.count(_a4) == 1, '臂尾锚点变了'\n"
        "    core = core.replace(_a4, _a4 + _stats)\n")

# 插到钩子注入之后（同一 compose 里）
key = "    assert _hook.strip(), '钩子文件是空的'\n"
assert t.count(key) == 1, '钩子段变了'
add = key + code
assert t.count("_stats") == 0
t = t.replace(key, add)

# 定义 _stats / _a4 放到 compose 开头附近（_hook 读取之后）
key2 = "    _hook = "
i = t.index(key2)
line_end = t.index('\n', i) + 1
decl = ("    _stats = " + repr(stats) + "\n")
t = t[:line_end] + decl + t[line_end:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('harness patched %d B' % len(t.encode()))
