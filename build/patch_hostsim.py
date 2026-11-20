import io
p = r'D:\cann_gcc_2026_mfg\tools\radius_hostsim.py'
s = io.open(p, encoding='utf-8').read()
old_ap = "    ap.add_argument('--keep', action='store_true')\n"
new_ap = ("    ap.add_argument('--keep', action='store_true')\n"
          "    ap.add_argument('--kernel', default=None,\n"
          "                    help='要抽 CORE 段的 kernel 源文件 (默认 v01)')\n")
assert old_ap in s and 'kernel' not in s.split('def main()')[1][:400]
s = s.replace(old_ap, new_ap, 1)
old_parse = "    a = ap.parse_args()\n    do_alg"
new_parse = ("    a = ap.parse_args()\n"
             "    global KERNEL\n"
             "    if a.kernel:\n"
             "        KERNEL = os.path.abspath(a.kernel)\n"
             "    do_alg")
assert old_parse in s
s = s.replace(old_parse, new_parse, 1)
n = s.count('core = extract_core()')
s = s.replace('core = extract_core()', 'core = extract_core(KERNEL)')
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched extract_core sites:', n)
