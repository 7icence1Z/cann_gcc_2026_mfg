import io, shutil, hashlib, sys
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
print('before', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'))
shutil.copyfile(P, P + '.bakv6')

OLD = '''    // ===== [v2277 VOTE] 40 核一致退出（回退判据必须与核号无关，否则屏障死锁）=====
    //   o0[0..40) 暂借为旗子；sv[0..40) 存原值、sv[40..80) 是旗子副本。shim 无 GM SetValue。
    LocalTensor<int64_t> sv = u.row32.ReinterpretCast<int64_t>();
    syncAll();
    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();
    // 必须等 40 核都 save 完才许写旗子：否则晚到的核把别的核的旗子(0)当成原值保存并复原，
    // 会把自己那 40 槽里本该是 -1 的槽冲成 0（实测 csr-c4-d2k64-f32 q0 的 i 行 31 个槽）。
    syncAll();
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)(40 + t), sv.GetValue((uint32_t)t)); }
    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);
    PipeBarrier<PIPE_ALL>();
    DataCopy(gO0, sv[40], 40);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    int32_t all = 0;
    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)t) != 0) { all = 1; } }
    syncAll();
    DataCopy(gO0, sv, 40);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    if (all) { return false; }
    return true;
}'''
NEW = '''    // ===== [v2277 VOTE] 40 核一致退出（判据必须与核号无关，否则屏障死锁）=====
    //   借 o0[0..160) 共 1280 B = 40 份 32 B；每核只写自己那份。整份覆盖会同时犯两个错：
    //   后写者盖掉别人的旗子；晚到者把别人的旗子当原值保存再复原 ⇒ q0 的 i 行 31 槽被冲成 0（实测）。
    LocalTensor<int64_t> sv = u.row32.ReinterpretCast<int64_t>();   // 256 槽：原值 [0,160) + 旗子块 [160,164)
    syncAll();
    DataCopy(sv, gO0, 160);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);
    for (int32_t t = 1; t < 4; ++t) { sv.SetValue((uint32_t)(160 + t), (int64_t)0); }
    PipeBarrier<PIPE_ALL>();
    DataCopy(gO0[(uint32_t)(bidI * 4)], sv[160], 4);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    int32_t all = 0;
    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)(t * 4)) != 0) { all = 1; } }
    syncAll();
    DataCopy(gO0, sv, 160);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    if (all) { return false; }
    return true;
}'''
if s.count(OLD) != 1:
    print('MISS', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW)
open(P, 'w', encoding='utf-8', newline='').write(s)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
