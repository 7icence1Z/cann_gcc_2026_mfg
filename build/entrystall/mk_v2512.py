# -*- coding: utf-8 -*-
"""v2512-t0til: 从 v2474-t4tab 逐字节复制 4 个源文件, 只在 tiling DMA 的 WaitFlag 之后插入
一个提前 return。唯一变量 = 提前返回点。"""
import os, shutil, hashlib, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2512-t0til')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

BLOCK = '''        //   ===== [v2512 · 唯一变量] 仪器：tiling 刚落地（`MTE2_S` 已排干）就返回 =====
        //   血统 = `v2474-t4tab` 逐字节 + 这一块。与 `v2511-t0top`（`radius()` 第一行 return）
        //   只差"这 48 B 同址 DMA 有没有发" ⇒ 同一窗口里
        //     `v2512(c1) - v2511(c1)` = 48 B tiling 往返（19 个核读同一行）的**全部**代价。
        //   再与 `v2503=c1 5.403`（tiling + 闸 + q0/q1 + 1 次同址 `o0[0]` 存）相减，1.543 µs
        //   就被拆成「tiling DMA」/「闸 + q0q1 + args 填充」/「同址存」三桶，一次读数定方向。
        //   ⚠️ 12 次 `GetValue` 里只留 `tvN` 一次**假消费**：它的唯一作用是让 UB 数据流进
        //      一个分支条件，从而**阻止编译器把 `DataCopyPad` 当死码删掉**（否则本发量的只是
        //      一道空 `WaitFlag`）。条件 `!= 0xFFFFFFFF` 对一切真实 tiling 恒真（`n <= 131072`），
        //      所以后面的闸/除法/args 全部不可达 ⇒ 本发**只量 GM 往返**，不量那 89 cycle 的
        //      标量读（那是另一个量，一次只量一个）。
        //   ⚠️ 本发**必然全 fail 本地门禁**（golden 全错、34 套全错）——仪器包的正常形态。
        //      它唯一要过的是「判题机编得过 + 给出 c1 读数」；WA 之后 2–8 格 `Skipped`，
        //      这是 `v623-entryfloor` 早已证过的既定行为，不是异常。
        if (tvN != 0xFFFFFFFFu) { return; }
'''


def main():
    if os.path.isdir(DST):
        assert DST.endswith(os.path.join('ops', 'radius', 'v2512-t0til')), DST
        print('DST exists -> rebuild:', DST)
        shutil.rmtree(DST)
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with open(kp, encoding='utf-8', newline='') as f:
        txt = f.read()
    assert '\r\n' not in txt
    anchor = ('        WaitFlag<HardEvent::MTE2_S>(0);\n'
              '        tvN    = tilUb.GetValue(0u);\n')
    assert txt.count(anchor) == 1, txt.count(anchor)
    txt = txt.replace(anchor, (anchor + BLOCK), 1)
    with open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    for rel in FILES:
        p = os.path.join(DST, rel)
        b = open(p, 'rb').read()
        t = b.decode('utf-8')
        ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
        print('%-34s %7d B %6d L md5=%s crlf=%d ctrl=%d fffd=%d'
              % (rel, len(b), t.count('\n'), hashlib.md5(b).hexdigest(),
                 t.count('\r\n'), len(ctrl), t.count('\ufffd')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
