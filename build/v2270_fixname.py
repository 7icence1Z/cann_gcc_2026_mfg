# -*- coding: utf-8 -*-
# v2265+ 把臂名从 RadiusC6XWin 改成 RadiusGlobalCSR<DD,FP16,Sync>；同步器用包自己的 DevSyncAll。
import io
P = r'build\v2270_c6run.py'
s = io.open(P, encoding='utf-8', newline='').read()
rep = [
    ("'namespace v36test { struct C6Sync {}; }   // 新臂内部只有 (void)sync ⇒ 任意空类型等价\\n'",
     "'namespace v36test { struct C6Sync { void operator()() const {} }; }   // [v2270] 同步器要有 operator()\\n'"),
    ("'    if (RadiusC6XWin<DD, FP16>(aa, v36test::C6Sync{})) { ++g_c6_true; return; }\\n'",
     "'    if (RadiusGlobalCSR<DD, FP16>(aa, v36test::C6Sync{})) { ++g_c6_true; return; }\\n'"),
    ("'__aicore__ __attribute__((noinline)) bool RadiusC6XWin('",
     "'__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR('"),
]
for o, n in rep:
    assert s.count(o) == 1, (o[:40], s.count(o))
    s = s.replace(o, n)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('arm name retargeted')
