# -*- coding: utf-8 -*-
"""v215b-case2 —— 一条命令改进制并重跑第 1 步（`E₂` 一出来就能立刻改包）。

背景：`N = kInstrBase*by + bx` 是唯一的编码。`kInstrBase` 必须 **> max(bx)**（否则
`N = base*by + bx` 会与 `(by+1, bx-base)` 撞车 ⇒ 读到错的 by），同时 `N` 必须 `<= E₂`，
否则写满全槽 ⇒ `p = 0.5`（退化标志）。所以 `E₂` 一变，base 可能要跟着变：

    E₂ = 160  ⇒ base = 16：by <= 9、bx <= 15 可解（16*9+15 = 159 <= 160）
    E₂ = 320  ⇒ base = 32：by <= 9、bx <= 31 可解（32*9+31 = 319 <= 320）
    （更一般：base = 32 对 E₂ >= 320 都成立；E₂ 更小就只能用 16）

本脚本做三件事：
  1. 按 `--e2`（或显式 `--base`）选定 base，把 `op_kernel/radius.cpp` 里的
     `constexpr int64_t kInstrBase = <旧>;` 改成 `<新>`（**只改这一行的数字**，LF 字节不动）；
  2. 打印文件 md5 前后、可解容量（max by / max bx）、以及"会不会溢出"的判断；
  3. 重跑 `build/check_v215b/encode_check.py`（第 1 步的独立 numpy 验证），原样透传它的退出码。

用法
----
    python build/check_v215b/rebuild_decode.py --e2 320
    python build/check_v215b/rebuild_decode.py --e2 160 --base 16
    python build/check_v215b/rebuild_decode.py --e2 320 --dry-run     # 只看打算怎么改
    python build/check_v215b/rebuild_decode.py --e2 320 --no-check    # 只改包，不跑验证
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KERNEL = ROOT / 'ops' / 'radius' / 'v215b-case2' / 'op_kernel' / 'radius.cpp'
CHECK = ROOT / 'build' / 'check_v215b' / 'encode_check.py'
LOG = ROOT / 'build' / 'check_v215b' / 'rebuild_decode_out.txt'
RE_CONST = re.compile(r'(constexpr int64_t kInstrBase = )(\d+)(;)')
VALID_BASES = (16, 32)

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass


def md5(b):
    return hashlib.md5(b).hexdigest()


def pick_base(e2):
    """E₂ ⇒ base 的对应关系（与 kernel 注释一致）。"""
    return 16 if e2 <= 160 else 32


def capacity(e2, base):
    """该 (E₂, base) 下可解的 by / bx 上限。"""
    max_by = max((by for by in range(1, 4097) if base * by + 1 <= e2), default=0)
    return max_by, base - 1


def main():
    ap = argparse.ArgumentParser(description='重设 v215b-case2 的 kInstrBase 并重跑 encode_check')
    ap.add_argument('--e2', type=int, required=True, help='用例 2 的 E₂ = M₂*K₂（平台读数反解出来的）')
    ap.add_argument('--base', type=int, default=None, choices=VALID_BASES,
                    help='显式指定进制；缺省按 E₂ 自动选（160⇒16, 否则 32）')
    ap.add_argument('--kernel', default=str(KERNEL), help='要改的 kernel 源文件')
    ap.add_argument('--dry-run', action='store_true', help='只打印打算怎么改，不落盘')
    ap.add_argument('--no-check', action='store_true', help='改完不跑 encode_check.py')
    a = ap.parse_args()

    kp = Path(a.kernel)
    if not kp.is_file():
        print('找不到 kernel: %s' % kp)
        return 2
    raw = kp.read_bytes()
    crlf = raw.count(b'\r\n')
    txt = raw.decode('utf-8')
    m = RE_CONST.search(txt)
    if not m:
        print('在 %s 里找不到 `constexpr int64_t kInstrBase = <n>;`' % kp)
        return 2
    old = int(m.group(2))
    new = a.base if a.base else pick_base(a.e2)
    max_by, max_bx = capacity(a.e2, new)

    print('== v215b-case2 重设进制 ==')
    print('   kernel      : %s' % kp)
    print('   E₂          : %d' % a.e2)
    print('   kInstrBase  : %d -> %d%s' % (old, new, '（无需改动）' if old == new else ''))
    print('   可解容量    : by <= %d、bx <= %d（N = %d*by+bx 最大可解 %d <= E₂=%d）'
          % (max_by, max_bx, new, new * max_by + max_bx, a.e2))
    print('   溢出后果    : N > E₂ ⇒ 写满全槽 (i,-1) ⇒ matched = E₂ ⇒ p = 0.5（可识别的退化标志）')
    print('   文件 md5    : %s（改前，CRLF %d 处）' % (md5(raw), crlf))
    if max_by < 1:
        print('   ⚠️ base=%d 时 by 的可解上限是 0（E₂ 太小）⇒ 换 base 或确认 E₂' % new)
    if a.e2 % 160 != 0:
        print('   ⚠️ E₂ = %d 不是 160 的整数倍；已确证 E₂ 必是 160 的倍数，先怀疑反解算错了' % a.e2)

    if a.dry_run:
        print('   [dry-run] 不落盘、不跑验证')
        return 0

    if old != new:
        new_txt = txt[:m.start(2)] + str(new) + txt[m.end(2):]
        new_raw = new_txt.encode('utf-8')
        if new_raw.count(b'\r\n') != crlf:
            print('   ✗ 改写会改变换行形态（CRLF %d -> %d），拒绝落盘'
                  % (crlf, new_raw.count(b'\r\n')))
            return 2
        kp.write_bytes(new_raw)
        raw = new_raw
        print('   已写回。文件 md5: %s' % md5(raw))
        # 复读确认
        back = RE_CONST.search(kp.read_bytes().decode('utf-8'))
        got = int(back.group(2)) if back else -1
        print('   复读确认    : kInstrBase = %d %s' % (got, 'OK' if got == new else '**不符**'))
        if got != new:
            return 2
    else:
        print('   文件未改动。')
    print('   ⚠️ 改完记得 `python build/check_v215b/e2e_kernel_check.py` 重新真编译验证一遍')

    if a.no_check:
        print('   [--no-check] 跳过 encode_check.py')
        return 0

    print('\n-- 重跑第 1 步：encode_check.py --bases %d --e2 %d --' % (new, a.e2))
    env = dict(__import__('os').environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, str(CHECK), '--bases', str(new), '--e2', str(a.e2)],
                       cwd=str(ROOT), capture_output=True, env=env)
    out = p.stdout.decode('utf-8', 'replace')
    err = p.stderr.decode('utf-8', 'replace')
    LOG.write_text(out + err, encoding='utf-8', newline='\n')
    # 只回显关键行（摘要 + 解码表结论），全文在 LOG
    for ln in out.splitlines():
        if (ln.startswith('[A]') or ln.startswith('[B]') or ln.startswith('[C]')
                or ln.startswith('    ⇒') or ln.startswith('== 总比对')
                or ln.startswith('RESULT') or ln.startswith('  E=%d,' % a.e2)
                or '歧义' in ln or '处不符' in ln or '次模拟' in ln):
            print('   ' + ln)
    if err.strip():
        print('   stderr: ' + err.strip()[-1500:])
    print('   完整输出: %s' % LOG)
    print('   encode_check 退出码 = %d' % p.returncode)
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
