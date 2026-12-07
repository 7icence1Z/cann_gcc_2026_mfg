import io, shutil, hashlib, sys
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
print('before', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'))
shutil.copyfile(P, P + '.bakv4')

OLD = '''    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)(40 + t), sv.GetValue((uint32_t)t)); }'''
NEW = '''    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();
    // 必须等 40 核都 save 完才许写旗子：否则晚到的核把别的核的旗子(0)当成原值保存并复原，
    // 会把自己那 40 槽里本该是 -1 的槽冲成 0（实测 csr-c4-d2k64-f32 q0 的 i 行 31 个槽）。
    syncAll();
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)(40 + t), sv.GetValue((uint32_t)t)); }'''
if s.count(OLD) != 1:
    print('MISS', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW)
open(P, 'w', encoding='utf-8', newline='').write(s)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
