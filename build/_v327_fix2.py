# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v327-vecgate3\op_kernel\radius.cpp'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
old = (
 "                        if (tt.GetValue((uint32_t)jj) <= 0.0f) { continue; }\n"
)
new = (
 "                        // [v327-fix2] **不许**用 `tt` 当逐点过滤器：`tt` 在块内被每条查询依次覆盖，\n"
 "                        //   扫完只剩\"最后一条未满查询\"的指示向量 ⇒ 对其它查询会把真命中判掉 ⇒ WA。\n"
 "                        //   （本地 4 条 fp32 !seg 用例构造性复现：74/196/327/1291 个 token 不等；\n"
 "                        //    删掉该过滤器后 4/4 与基线逐字节相同。）\n"
 "                        //   代价：开门的 64 点块内 64 点全做精确复核 —— 门的作用是\"跳过 90% 的块\"，\n"
 "                        //   这一层细过滤最多省 2×，不值得为它冒 WA。\n"
)
assert t.count(old) == 1, t.count(old)
t = t.replace(old, new)
io.open(P, 'wb').write(t.encode('utf-8'))
print('删除完成，字节 =', len(t.encode('utf-8')))
print('残留 tt.GetValue:', t.count('tt.GetValue'))
