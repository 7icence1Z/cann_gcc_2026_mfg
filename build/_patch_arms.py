# -*- coding: utf-8 -*-
"""Add the A6 (SetScheduleMode(1)) arm to build/devlab/entry_arms.sh."""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

OLD_HOST = """patch_host () {  # $1 = 0 (原样) | 1 (block_dim=1)
python3 - "$H" "$1" <<'PY'
import io, re, sys
hp, onep = sys.argv[1], sys.argv[2] == '1'
h = io.open('/tmp/radius_base_host.cpp', encoding='utf-8').read()
if onep:
    new, n = re.subn(r'context->SetBlockDim\\(block_dim\\);',
                     'block_dim = 1;\\n        context->SetBlockDim(block_dim);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    h = new
    print('host armed block_dim=1')
io.open(hp, 'w', encoding='utf-8').write(h)
PY
}"""

NEW_HOST = """patch_host () {  # $1 = 0(原样) | 1(block_dim=1) | sched(SetScheduleMode(1))
python3 - "$H" "$1" <<'PY'
import io, re, sys
hp, mode = sys.argv[1], sys.argv[2]
h = io.open('/tmp/radius_base_host.cpp', encoding='utf-8').read()
if mode == '1':
    h, n = re.subn(r'context->SetBlockDim\\(block_dim\\);',
                   'block_dim = 1;\\n        context->SetBlockDim(block_dim);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed block_dim=1')
elif mode == 'sched':
    h, n = re.subn(r'context->SetBlockDim\\(block_dim\\);',
                   'context->SetBlockDim(block_dim);\\n        context->SetScheduleMode(1);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed SetScheduleMode(1)')
io.open(hp, 'w', encoding='utf-8').write(h)
PY
}"""

OLD_APPLY = """    A5) patch_kernel A4; patch_host 1 ;;
  esac"""
NEW_APPLY = """    A5) patch_kernel A4; patch_host 1 ;;
    A6) patch_kernel A0; patch_host sched ;;
  esac"""

assert OLD_HOST in s, 'host block not found'
s = s.replace(OLD_HOST, NEW_HOST)
assert OLD_APPLY in s, 'apply block not found'
s = s.replace(OLD_APPLY, NEW_APPLY)
s = s.replace('for arm in A0 A1 A2 A3 A4 A5; do', 'for arm in A0 A1 A2 A3 A4 A5 A6; do')
s = s.replace('echo "      A0-A1   = 我们代码真活的价（判题机上已知 ≈9.0 µs）。"',
              'echo "      A0-A1   = 我们代码真活的价（判题机上已知 ≈9.0 µs）；A6 vs A0 = SetScheduleMode(1) 的价。"')
io.open(P, 'w', encoding='utf-8').write(s)
print('patched entry_arms.sh -> %d B' % len(s))
print('A6 present:', 'A6) patch_kernel A0' in s, '| loop:', 'A0 A1 A2 A3 A4 A5 A6' in s)
