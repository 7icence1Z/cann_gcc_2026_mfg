"""一发读数的算术台：把 precision_ratio 翻译成"同意元素个数"，并把队列里每一包的
**预登记读数**算成关于 (E, f0') 的表达式。

存在的理由（AGENTS 教训 9 / 11）：中间值的唯一合法用法是"否证"，而否证必须先知道
"在任何竞争假设下这个读数应该等于多少"。这个脚本就是那张对照表，别在四点钟心算。

用法
  python tools/shotread.py consts                       # 打印与 E 无关的常数读数
  python tools/shotread.py match  --p 0.56875 --E 160   # p + E -> matched（必须是整数）
  python tools/shotread.py e      --p 0.1250            # v204 仪器：E = 20/p
  python tools/shotread.py table  --E 160 --f0 0.4      # 每包在一组假设下的预测读数
"""
import argparse
import sys

# ---- 与 E 无关的实测比例（见 build/overnight/CORRECTION_1118.md §5） -------------
FILL = 159.0 / 160.0     # golden 填充率 F/E
EMPTY = 1.0 / 160.0      # golden 空槽率 Z/E
C_PROBE = 40             # v204 仪器在末 C 个槽上写 (i,-1)


def _round_trip(p, e):
    """把 p 还原成整数 matched，并报告与网格的残差。"""
    m = p * 2.0 * e
    mi = round(m)
    resid = abs(m - mi)
    return mi, resid


def cmd_consts(_a):
    print("与 E 无关的常数读数（预登记用）")
    print("  v207 (o0=-2, o1= j      )  全局号全对          ->  F/(2E) = %.6f" % (FILL / 2))
    print("  v208 (o0=-2, o1= j-xb   )  局部号全对          ->  F/(2E) = %.6f" % (FILL / 2))
    print("  v209 (o0= i, o1= -1     )  row0 是全局号       ->  0.503125 = 161/320（补洞仍写 (-1,-1) ⇒ 空槽白送 2 分）")
    print("  v209                        row0 是局部号       ->  (F_y0 + 2Z)/(2E)，F_y0 = py[b]==0 的命中槽数")
    print("  v204 仪器                   row0 是全局号       ->  C/(2E) = E/20 的倒数")
    print("  v205 (row1=j-xb) under 题面 golden            ->  f0' + Z/E = f0' + %.6f" % EMPTY)
    print("  v206 (row0=i-yb, row1=j) under 题面 golden    ->  Z/E = %.6f（几乎全空）" % EMPTY)
    print("  全空探针 (v186, 恒 (-1,-1))                    ->  Z/E = %.6f" % EMPTY)
    print()
    print("  判读铁律：0.496875 与 0.5 相差 0.003125，5 位小数足以分开；")
    print("            但 f0' 未知时 'f0'·0.4969' 一串值都可疑，必须靠 v207/v208 两发夹死。")


def cmd_match(a):
    mi, resid = _round_trip(a.p, a.E)
    print("p = %.8f  E = %d  =>  matched = p*2E = %.4f  -> 整数 %d  (残差 %.2e)"
          % (a.p, a.E, a.p * 2 * a.E, mi, resid))
    if resid > 5e-4:
        print("  ⚠️ 残差过大：要么 E 错，要么读到的是别的量。**不许**继续换算（教训 9）。")
        return 1
    print("  未命中元素 = 2E - matched = %d" % (2 * a.E - mi))
    print("  折算槽 = 上面一半（逐元素、D=2E）")
    return 0


def cmd_e(a):
    if a.p <= 0:
        print("p <= 0：仪器没落到 40 个槽上（或 golden 全是 (-1,-1)）=> E 不可读。")
        return 1
    e = (C_PROBE / 2.0) / a.p
    print("v204: E = C/(2p) = %d/(2*%.8f) = %.4f" % (C_PROBE, a.p, e))
    if abs(e - round(e)) > 0.02:
        print("  ⚠️ 不是整数 => 前提（golden row0 = 全局号）可能不成立，或 C 被 E/2 裁剪。")
        return 1
    e = round(e)
    if e % 160:
        print("  ⚠️ E=%d 不是 160 的倍数 => 与 Z=E/160 为整数的实测事实冲突。" % e)
        return 1
    print("  ✅ E = %d（C=40 未被裁剪，需 E>=80；160 的倍数 OK）" % e)
    return 0


def cmd_table(a):
    E, f0 = a.E, a.f0
    F, Z = round(FILL * E), round(EMPTY * E)

    def half_plus(f0v):
        """只有 b==0 那一维对得上（另一维恒对）时：2f0F + F(1-f0) + 2Z"""
        return (F * (1.0 + f0v) + 2.0 * Z) / (2.0 * E)

    def only_b0(f0v):
        """两维都只在 b==0 对：2f0F + 2Z"""
        return (2.0 * f0v * F + 2.0 * Z) / (2.0 * E)

    rows = [
        ("v202-faithful      golden=题面                 ", 1.0),
        ("v202-faithful      golden=题面+row1局部        ", half_plus(f0)),
        ("v207-jmeter        golden row1=全局 j        ", F / (2.0 * E)),
        ("v207-jmeter        golden row1=局部 j-xb     ", f0 * F / (2.0 * E)),
        ("v208-jmeter-local  golden row1=局部 j-xb     ", F / (2.0 * E)),
        ("v208-jmeter-local  golden row1=全局 j        ", f0 * F / (2.0 * E)),
        ("v209-row0probe     golden row0=全局 i        ", (F + 2.0 * Z) / (2.0 * E)),
        ("v209-row0probe     golden row0=局部 i-yb     ", (f0 * F + 2.0 * Z) / (2.0 * E)),
        ("v204-emeter        golden row0=全局 i        ", C_PROBE / (2.0 * E)),
        ("v205-row1local     golden=题面(全局)         ", half_plus(f0)),
        ("v205-row1local     golden=题面+row1局部       ", 1.0),
        ("v206-localboth     golden=题面(全局)         ", only_b0(f0)),
        ("v206-localboth     golden=题面+row1局部       ", half_plus(f0)),
        ("v206-localboth     golden=题面+两行都局部     ", 1.0),
        ("(参考) 全空探针 v186 恒 (-1,-1)              ", 2.0 * Z / (2.0 * E)),
    ]
    print("E = %d  (F = %d 填, Z = %d 空)   f0' = %.4f（批 0 的槽占比，**未验证**）" % (E, F, Z, f0))
    print("-" * 78)
    for name, p in rows:
        print("  %s  p = %.6f" % (name, p))
    print("-" * 78)
    print("注意：这些是**预登记**对照值。用例 2 每次提交重随机 => f0' 会变，跨炮不可比。")
    print("      与 f0' 无关的只有三个：1.0 / 0.496875（=159/320）/ 0.503125（=161/320）。")


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("consts"); p1.set_defaults(fn=cmd_consts)
    p2 = sub.add_parser("match"); p2.add_argument("--p", type=float, required=True)
    p2.add_argument("--E", type=int, required=True); p2.set_defaults(fn=cmd_match)
    p3 = sub.add_parser("e"); p3.add_argument("--p", type=float, required=True)
    p3.set_defaults(fn=cmd_e)
    p4 = sub.add_parser("table"); p4.add_argument("--E", type=int, required=True)
    p4.add_argument("--f0", type=float, default=0.4); p4.set_defaults(fn=cmd_table)
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
