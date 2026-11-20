# -*- coding: utf-8 -*-
import io
p = r'D:\cann_gcc_2026_mfg\build\devlab\slim\mk379.py'
s = io.open(p, encoding='utf-8', newline='').read()

pairs = [
    ("    # ---- 2. 该臂的调用点 ----",
     "    snap(src, '00_base_v373')\n\n    # ---- 2. 该臂的调用点 ----"),
    ("    # ---- 3. 死分支：NRC_GM_PLANE 恒 0",
     "    snap(src, '01_cut_v325_arm')\n\n    # ---- 3. 死分支：NRC_GM_PLANE 恒 0"),
    ("    # ---- 4. 两条门控臂（不可达）----",
     "    snap(src, '02_drop_NRC_GM_PLANE')\n\n    # ---- 4. 两条门控臂（不可达）----"),
    ("    # ---- 5. 只被上一条删掉的东西引用的常量 ----",
     "    snap(src, '03_cut_vecgate_arms')\n\n    # ---- 5. 只被上一条删掉的东西引用的常量 ----"),
    ("    # ---- 6. 两条门控臂的调用点 ⇒ 只留稠密臂 ----",
     "    snap(src, '04_drop_dead_grid_consts')\n\n    # ---- 6. 两条门控臂的调用点 ⇒ 只留稠密臂 ----"),
    ("    # ---- 7. spin 计时尺（host 硬写 0 ⇒ 循环永不执行）----",
     "    snap(src, '05_merge_call_sites')\n\n    # ---- 7. spin 计时尺（host 硬写 0 ⇒ 循环永不执行）----"),
    ("    wr(kp, src)\n\n    # ---- 8. host",
     "    snap(src, '06_cut_spin')\n    wr(kp, src)\n\n    # ---- 8. host"),
    ("if __name__ == '__main__':\n    main()",
     "if __name__ == '__main__':\n    main()\n"
     "    if '--stages' in sys.argv:\n"
     "        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_stages')\n"
     "        os.makedirs(d, exist_ok=True)\n"
     "        for lab, txt in STAGES:\n"
     "            fn = os.path.join(d, lab + '.cpp')\n"
     "            with io.open(fn, 'w', encoding='utf-8', newline='\\n') as f:\n"
     "                f.write(txt)\n"
     "            print('  stage %-26s %6d B' % (lab, len(txt.encode('utf-8'))))\n"
     "        print('stages -> %s  (%d)' % (d, len(STAGES)))"),
]
for a, b in pairs:
    assert s.count(a) == 1, ('anchor count', a[:40], s.count(a))
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
