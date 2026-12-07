# -*- coding: utf-8 -*-
# 把残留的"探针 1"补丁逐条反打回干净态（备份被污染了，按已知改动反推）。
import io
import shutil

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), repr(old[:70]))
    s = s.replace(old, new, cnt)


rep('    int32_t over = 0;', '    bool over = false;')
rep('{ over = 5; continue; }', '{ over = true; continue; }')
rep('{ over = 6; continue; }', '{ over = true; continue; }')
rep('{ over = 1; continue; }', '{ over = true; continue; }')
rep('{ over = 2; continue; }', '{ over = true; continue; }')
rep('{ over = 3; continue; }', '{ over = true; continue; }')
rep('{ over = 4; continue; }', '{ over = true; continue; }')
rep("""        if (bidI == 0) {
            int32_t ngn = 0;
            for (int32_t t = 0; t < nPool; ++t) {
                if (poolJ.GetValue((uint32_t)t) < 0) { ++ngn; }
            }
            LocalTensor<int64_t> pv = u.hits.ReinterpretCast<int64_t>();
            pv.SetValue((uint32_t)(300 + 2 * s), (int64_t)nPool);
            pv.SetValue((uint32_t)(301 + 2 * s), (int64_t)ngn);
            DataCopy(gO0[(uint32_t)(300 + 2 * s)], pv[(uint32_t)(300 + 2 * s)], 2);
        }
""", '')
rep("""    sv.SetValue((uint32_t)(40 + bidI), (int64_t)nRes);
    sv.SetValue((uint32_t)(80 + bidI), (int64_t)over);
    sv.SetValue((uint32_t)(120 + bidI), (int64_t)nqc);
    sv.SetValue((uint32_t)(160 + bidI), (int64_t)cw);""",
    '    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);')
rep('    DataCopy(gO0, sv[40], 200);', '    DataCopy(gO0, sv[40], 40);')
rep("""    syncAll();
    PipeBarrier<PIPE_ALL>();
    syncAll();
    (void)all;
    return true;   // 探针""",
    """    syncAll();
    DataCopy(gO0, sv, 40);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    if (all) { return false; }
    return true;""")
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
shutil.copyfile(P, P + '.bakp')          # 干净备份，供后续探针 restore
print('cleaned, %d B' % len(s.encode()))
