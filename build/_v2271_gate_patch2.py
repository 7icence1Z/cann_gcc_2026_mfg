# -*- coding: utf-8 -*-
"""给 build/v2271_gate.py 加：① 密度边界三档用例（h<64 / h≈64 / h>64）；
② `V2271_NOGATE=1` ⇒ 本地把密度门换成 `if (false)`（**只改本地 TU，不改包**），
   用来证明"若日后把门降下来，稀疏档语义仍然精确"。"""
import io

P = r'build\v2271_gate.py'
s = io.open(P, encoding='utf-8', newline='').read()

OLD_CASES = "        ('d2-f32', 16385, 512, 2, 64, 12.0, 'f32', 0, False, 40, 'out'),"
NEW_CASES = ("        ('d2-f32', 16385, 512, 2, 64, 12.0, 'f32', 0, False, 40, 'out'),\n"
             "        # 密度三档（half=40 ⇒ h = 16385·pi·r^2/6400；hEst 实测约 4.3x h）\n"
             "        ('hsp-h37-n16385', 16385, 512, 2, 64, 2.15, 'f16', 0, False, 40, 'out'),\n"
             "        ('hsp-h64-n16385', 16385, 512, 2, 64, 2.83, 'f16', 0, False, 40, 'in'),\n"
             "        ('hsp-h300-n16385', 16385, 512, 2, 64, 6.10, 'f16', 0, False, 40, 'in'),")
assert s.count(OLD_CASES) == 1
s = s.replace(OLD_CASES, NEW_CASES)

OLD_ANC = "    if os.environ.get('V2271_DBG') == '1':"
NEW_ANC = """    if os.environ.get('V2271_NOGATE') == '1':
        _g = 'if (!(hEst >= (float)(int32_t)(4 * (int32_t)U::KK))) { return false; }'
        assert _g in core, _g
        core = core.replace(_g, 'if (false) { return false; }')
""" + OLD_ANC
assert s.count(OLD_ANC) == 1
s = s.replace(OLD_ANC, NEW_ANC)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('gate.py: 三档密度用例 + V2271_NOGATE 就绪')
