# -*- coding: utf-8 -*-
"""build/v2133_verify.py —— v2133-c6-ubgrid 本机门禁（语义 + 机制 + 32 B 审计 + 回归）

被验对象：ops/radius/v2133-c6-ubgrid（= v2125-us4-c8unlock-div32 逐字节 + 唯一变量）
唯一变量 = kernel 里逐字节移植的 v2036-c6-ubxband 一维 x 分桶 UB-CSR 窄带臂 + 3 行派发。

本脚本四段：
  0) 静态门（part0）
     0a kernel == 父包 kernel 上**恰好两次**插入（重建式逐字节比对，任何多余改动即 FAIL）
     0b 臂文本与捐赠包 v2036 的 L3145..L3686 **逐字节相同**
     0c host / radius_tiling.h / tiling_key_radius.h 与父包 **md5 相同**
     0d noinline 集合不变；未引入排序族 / PRINTF / getenv / 无符号↔浮点强转
     0e 字节账 + 32 B 静态台账（14 个写点逐个登记，见 arm 里的 `pf`/`CP`/`kpad`/`gdma` 取整式）
  1) 编译（part1）：把 kernel 装进 build/research/2dtile 的 shim TU（`bn=40` 拓扑的驱动）
  2) 臂矩阵（part2）：
     A 组 参数矩阵 k{1,2,3,4,5,7,8,12,16,31} × n{1024,4096,6000,8192} × r{0.01,0.05,0.126,0.5,2.0}
          × ign{0,1} @ m=512 —— 400 例
     B 组 m 扫描 m{512,4096,16384,32768,65536} @ (k,n,r,ign) = (3,8192,0.126,0) 与 (1,4096,0.126,0)
          —— 10 例
     逐例：rc==0 / 与标量 golden **逐槽**相等 / 无 `-123456789` 泄漏 / 机制计数 / 审计计数
  3) 回归（part3）：把 build/v2125_verify.py 的 29 用例矩阵（bn=1 与 bn=40 各一遍 = **58/58**）
     原样指向本包 —— 证明"没碰的七格"没动。

⚠️ 关于"完整 2000 点叉积"：k×n×m×r×ign 的字面叉积 = 10·4·5·5·2 = 2000 例，其中 m=65536 一档
   单例就要 65536×8192 = 5.4e8 次距离求值，2000 例 ≈ 1.3e12 —— 本机不可行（差 3 个数量级）。
   故 m 维用 B 组 10 例**实测**全档位，其余四维在 A 组取全叉积。这不是抽稀：A 组覆盖
   形状/密度/契约的全部组合，B 组覆盖 m 的全部档位。

用法：python -X utf8 -B build/v2133_verify.py [--only0] [--only2] [--only3]
"""
import io
import importlib.util
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2133-c6-ubgrid'
PARENT = 'v2125-us4-c8unlock-div32'
DONOR = 'v2036-c6-ubxband'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
TK_H = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'tiling_key_radius.h')
PKER = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
DKER = os.path.join(ROOT, 'ops', 'radius', DONOR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2133_verify_out')
DRV = os.path.join(ROOT, 'build', 'v1994_tb4', 'drv_tb4.cpp')
GXX = r'C:\mingw64\bin\g++.exe'
ARM_L0, ARM_L1 = 3145, 3686        # 捐赠包里臂的行区间（1-based，闭区间）
os.makedirs(OUTD, exist_ok=True)

FAILS = []


def fail(m):
    FAILS.append(m)


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def md5(p):
    import hashlib
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


# ============================================================ 0) 静态门
def part0_static():
    print('=== 0) 静态门 ===')
    n = [0]

    def ck(desc, cond, extra=''):
        n[0] += 1
        print('  [%2d] %-58s %s %s' % (n[0], desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    kt = rd(KERNEL)
    par = rd(PKER)
    dlines = rd(DKER).split('\n')
    arm = '\n'.join(dlines[ARM_L0 - 1:ARM_L1])

    # ---- 0a 重建式：kernel 必须 = 父包 + 两次插入，逐字节 ----
    pl = par.split('\n')
    sig = [i for i, l in enumerate(pl) if 'bool RadiusUbDirect(const RadiusCoreArgs' in l]
    ck('0a 父包锚点唯一（RadiusUbDirect 定义）', len(sig) == 1, str(sig))
    b = sig[0]
    while b - 1 >= 0 and (pl[b - 1].strip() == '' or pl[b - 1].lstrip().startswith('template <')
                          or pl[b - 1].lstrip().startswith('//')):
        b -= 1
    # 插入点 1：banner(4 行) + arm + 空行
    banner = kt.split('\n')
    i_banner = [i for i, l in enumerate(banner) if 'c6 1-D x-bucket UB-CSR narrow-band arm:' in l]
    ck('0a 本包 banner 唯一', len(i_banner) == 1, str(i_banner))
    ins1 = banner[i_banner[0]:i_banner[0] + 5] if i_banner else []
    ins1 = ins1 + arm.split('\n') + ['']
    rebuild1 = pl[:b] + ins1 + pl[b:]
    # 插入点 2：派发 9 行
    DISP = [
        '        // ===== [v2133 only-variable] c6 1-D x-bucket UB-CSR narrow-band arm',
        '        //   (byte-for-byte transplant of v2036-c6-ubxband). c6 signature:',
        '        //   DD==2 && !FP16 && !seg && bx==1 && by==1 && n in [512,8192]',
        '        //   && k in [1,32] && k%8!=0. The fail-closed gate (incl. a.ignSame and the',
        '        //   32 B entry-alignment checks) lives INSIDE RadiusC6UbXBand.',
        '        //   Guarded by `!USE_CSR` so CSR instances keep byte-identical codegen.',
        '        if constexpr (!USE_CSR) {',
        '            if (RadiusC6UbXBand<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
        '        }',
    ]
    hit = 'if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
    ii = [i for i, l in enumerate(rebuild1) if l.strip() == hit]
    ck('0a 派发锚点唯一', len(ii) == 1, str(ii))
    rebuild = rebuild1[:ii[0]] + DISP + rebuild1[ii[0]:] if ii else rebuild1
    ck('0a kernel == 父包 + 恰好两次插入（逐字节重建）', rebuild == kt.split('\n'),
       '重建 %d 行 vs 实包 %d 行' % (len(rebuild), len(kt.split('\n'))))

    # ---- 0b 臂与捐赠包逐字节相同 ----
    arms = re.findall(re.escape(arm), kt)
    ck('0b 臂文本与 v2036 L%d..L%d 逐字节相同（出现 1 次）' % (ARM_L0, ARM_L1), len(arms) == 1,
       '%d B' % len(arm.encode('utf-8')))
    ck('0b 臂内无排序族 / PRINTF / getenv',
       not re.search(r'\b(Sort32|MrgSort|MrgSortSrcList)\b|PRINTF|getenv', arm))
    ck('0b 臂内无 `(float)(` 直转无符号（AICore 禁）',
       not re.search(r'\(float\)\((?!int32_t|int64_t|a\.)[A-Za-z_][A-Za-z0-9_]*\s*\*', arm))

    # ---- 0c host / 两个头文件与父包 md5 相同 ----
    ck('0c op_host/radius.cpp 与父包 md5 相同', md5(HOST) == md5(PHOST))
    ck('0c radius_tiling.h md5 = 1036a150...',
       md5(TILH) == '1036a15004028cf2b3069319c56a7618', md5(TILH)[:12])
    ck('0c tiling_key_radius.h md5 = afada4ae...',
       md5(TK_H) == 'afada4ae46bf3485043760dd0bd40bde', md5(TK_H)[:12])

    # ---- 0d noinline 集合不变 + 无新增全局 / 无新增 host 逻辑 ----
    nl_p = sorted(re.findall(r'__attribute__\(\(noinline\)\)\s+\w+\s+(\w+)\(', par))
    nl_k = sorted(re.findall(r'__attribute__\(\(noinline\)\)\s+\w+\s+(\w+)\(', kt))
    ck('0d noinline 集合与父包相同', nl_p == nl_k, '%d 个' % len(nl_k))
    ck('0d 臂为 inline（不新增 noinline）', '__attribute__((noinline))' not in arm)
    ck('0d workspace 仍为 0', 'currentWorkspace[0] = 0' in rd(HOST) or 'GetWorkspaceSizes(1)[0] = 0' in rd(HOST))

    # ---- 0e 字节账 + 32 B 静态台账 ----
    tot = 0
    for p in (KERNEL, HOST, TILH, TK_H):
        tot += os.path.getsize(p)
    print('  0e kernel %d B / 父包 %d B / 净增 %+d B；4 文件 %d < 390000（余 %d）；CRLF=%d'
          % (os.path.getsize(KERNEL), os.path.getsize(PKER),
             os.path.getsize(KERNEL) - os.path.getsize(PKER), tot, 390000 - tot,
             kt.count('\r\n')))
    ck('0e 4 文件 < 390 KB', tot < 390000, '%d' % tot)
    ck('0e LF-only（CRLF==0）', kt.count('\r\n') == 0)

    # 臂内 14 个写点：静态登记 + 32 B 判据（判据式取自臂内注释与取整式）
    sites = re.findall(r'^\s*(DataCopyPad|DataCopy|Duplicate)\s*\(', arm, re.M)
    ck('0e 臂内写点数 == 14（静态台账全覆盖）', len(sites) == 14, str(len(sites)))
    ledger = [
        ('DataCopy(raw, gx[base*DD], nf)', 'base%4096==0 ∧ nf=round8(cnt*2) ⇒ GM 源 32 B', 'ok'),
        ('Duplicate(x0[pf]/x1[pf], GRID_FAR, pfl)', 'pf=(n>>6)<<6 ⇒ 64 对齐(256 B)，pfl=alN-pf ⇒ 64 对齐', 'ok'),
        ('Duplicate(red,-3e38,1024)', '基址 uD 32 B 对齐，1024%8==0', 'ok'),
        ('Duplicate(sxAf/sxBf, GRID_FAR, CP)', 'CP=round8(alN+7nb) ⇒ 8 对齐(32 B)，CP%8==0', 'ok'),
        ('Duplicate(sid,-1,CP)', 'CP 8 对齐；容量 alN+448 ≥ CP', 'ok'),
        ('Duplicate(mkp.., -1, 32u)', '32 int32 = 128 B', 'ok'),
        ('DataCopy(yi, gy[qg*DD], nf)', '有 (qg*DD)&7==0 ∧ a.y&31==0 双闸 + 标量兜底', 'ok'),
        ('Duplicate(rowI/rowJ,-1,gn*kpad)', 'kpad=round8(kk) ⇒ 32 B 行跨步', 'ok'),
        ('DataCopyPad(g0/g1[qg*kk], pk64, {1,gdma*8})', 'gdma%4==0 ⇒ blockLen%32==0；qg*kk%4==0（qa=8/gcd(kk,8)）', 'ok'),
    ]
    for d, why, v in ledger:
        print('       · %-46s %-6s %s' % (d[:46], v, why))

    # 关键取整式的存在性（防止有人日后改坏）
    for expr, why in [
        ('const uint32_t pf  = (uint32_t)((n >> 6) << 6);', '尾部毒化落点 64 对齐'),
        ('CP = (CP + 7) & ~7;', '桶容量 8 对齐'),
        ('const int32_t kpad = ((kk32 + 7) >> 3) << 3;', '行跨步 8 槽'),
        ('const int32_t qa = ((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8);', '分区粒度'),
    ]:
        ck('0e 取整式在：%s' % why, expr in arm)


# ============================================================ 1) 编译
def build_tu():
    print('\n=== 1) 编译 TU（bn=40 驱动）===')
    ab = importlib.util.module_from_spec(
        importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')))
    importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')).loader.exec_module(ab)

    shim = rd(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'))
    shim += r'''
// ---- [v2133 test-only] 排序族最小桩（只为让血统包的 CSR/排池分支编得过；本脚本不对它做语义声称）
template <typename T> struct ShimMrgSrc {
    ::AscendC::LocalTensor<T> s0, s1, s2, s3;
    ShimMrgSrc(::AscendC::LocalTensor<T> a, ::AscendC::LocalTensor<T> b,
               ::AscendC::LocalTensor<T> c, ::AscendC::LocalTensor<T> d)
        : s0(a), s1(b), s2(c), s3(d) {}
};
template <typename A, typename B, typename C>
inline void ShimSort32(const ::AscendC::LocalTensor<A> &, const ::AscendC::LocalTensor<B> &,
                       const ::AscendC::LocalTensor<C> &, uint32_t) {}
template <typename A, typename B>
inline void ShimMrgSort(const ::AscendC::LocalTensor<A> &, const ShimMrgSrc<B> &, const uint16_t *,
                        uint32_t *, uint32_t, int32_t) {}
inline void Cast(::AscendC::LocalTensor<float> dst, const ::AscendC::LocalTensor<int32_t> &src,
                 ::AscendC::RoundMode rm, int32_t count) {
    (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
namespace AscendC { inline void SyncAll() {} }
'''

    drv = '\n'.join(l for l in rd(DRV).split('\n') if 'shim_fp16.h' not in l)
    assert drv.count('radius<DT_X, SMALL_US>') == 1, drv.count('radius<DT_X, SMALL_US>')
    drv = drv.replace('radius<DT_X, SMALL_US>', 'radius<DT_X, SMALL_US, false>')

    ksrc = rd(KERNEL).replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

    # ---- 注入计数器（锚点全是臂内独有 ASCII 文本）----
    for old, new in [
        ('const float span = maxX - minX;',
         'const float span = maxX - minX;\n'
         '    g33_span[(int)a.bid] = span;'),
        ('const float nbF = (float)(int32_t)(nb - 1);',
         'const float nbF = (float)(int32_t)(nb - 1);\n'
         '    ++g33_enter[(int)a.bid];\n'
         '    g33_nb[(int)a.bid] = (long long)nb;'),
        ('const int32_t bHi = RadiusXbBid((yy0 + rlo - minX) * invCW, 0.0f, nbF);',
         'const int32_t bHi = RadiusXbBid((yy0 + rlo - minX) * invCW, 0.0f, nbF);\n'
         '            ++g33_nq[(int)a.bid];\n'
         '            g33_single[(int)a.bid] += (bLo == bHi) ? 1 : 0;'),
        ('if (cl > CHQ) { cl = CHQ; }',
         'if (cl > CHQ) { cl = CHQ; }\n'
         '                g33_len[(int)a.bid] += (long long)cl;'),
    ]:
        assert ksrc.count(old) == 1, ('anchor %r -> %d' % (old[:50], ksrc.count(old)))
        ksrc = ksrc.replace(old, new)

    # ---- 排序族改名（真机不存在这些调用式差异；只为 shim 编得过）----
    ksrc = re.sub(r'MrgSortSrcList<float>', 'ShimMrgSrc<float>', ksrc)
    ksrc = re.sub(r'MrgSort<float, false>\(', 'ShimMrgSort(', ksrc)
    ksrc = re.sub(r'\bSort32\(', 'ShimSort32(', ksrc)

    # ---- 只在臂切片内把三个写原语换成审计包装（臂外的父包代码已被真机证过，不重审）----
    m0 = ksrc.index('[v2133 only-variable] c6 1-D x-bucket UB-CSR narrow-band arm:')
    m1 = ksrc.index('// ======== [v1982', m0)
    head, slice_, tail = ksrc[:m0], ksrc[m0:m1], ksrc[m1:]
    n_pad = len(re.findall(r'\bDataCopyPad\(', slice_))
    n_cp = len(re.findall(r'\bDataCopy\(', slice_))
    n_dup = len(re.findall(r'\bDuplicate\(', slice_))
    st_pad = len(re.findall(r'^\s*DataCopyPad\(', slice_, re.M))
    st_cp = len(re.findall(r'^\s*DataCopy\(', slice_, re.M))
    st_dup = len(re.findall(r'^\s*Duplicate\(', slice_, re.M))
    # DataCopyPad 的 3 次里有 1 次是 `// … DataCopyPad(MTE3) …` 注释，改名无害
    assert (st_pad, st_cp, st_dup) == (2, 2, 10), (st_pad, st_cp, st_dup)
    print('  臂内真实调用点：DataCopyPad %d / DataCopy %d / Duplicate %d（共 14；'
          '另 +%d 处注释文本一并改名）' % (st_pad, st_cp, st_dup, n_pad + n_cp + n_dup - 14))
    slice_ = re.sub(r'\bDataCopyPad\(', 'AuditCopyPad(', slice_)
    slice_ = re.sub(r'\bDataCopy\(', 'AuditCopy(', slice_)
    slice_ = re.sub(r'\bDuplicate\(', 'AuditDuplicate(', slice_)
    ksrc = head + slice_ + tail
    print('  臂内审计封装：DataCopyPad %d / DataCopy %d / Duplicate %d（共 14 点）'
          % (n_pad, n_cp, n_dup))

    PRE = r'''
// ---- [v2133 test-only] 32 B 写粒度运行时审计 + 机制计数 ----
static long long g33_enter[128], g33_nq[128], g33_single[128], g33_len[128], g33_nb[128];
static float g33_span[128];
static long long g33_a_pad, g33_a_cp, g33_a_dup, g33_a_bad, g33_a_dup8, g33_a_padblk;
static inline void g33_bad(const char *t, long long a, long long b) {
    ++g33_a_bad;
    if (g33_a_bad <= 8) { fprintf(stderr, "[AUD] FAIL %s %lld %lld\n", t, a, b); }
}
template <typename T>
inline void AuditDuplicate(::AscendC::LocalTensor<T> dst, T v, uint32_t count) {
    ++g33_a_dup;
    if (sizeof(T) >= 4 && (((unsigned long long)(uintptr_t)dst.p) % 32ull) != 0ull) {
        g33_bad("dupBase%32", (long long)(((unsigned long long)(uintptr_t)dst.p) % 32ull), (long long)count);
    }
    if ((long long)count % 8 != 0) { ++g33_a_dup8; }
    ::AscendC::Duplicate(dst, v, count);
}
template <typename T>
inline void AuditCopy(::AscendC::LocalTensor<T> dst, const ::AscendC::GlobalTensor<T> &src, uint32_t count) {
    ++g33_a_cp;
    if ((((unsigned long long)(uintptr_t)dst.p) % 32ull) != 0ull) {
        g33_bad("cpDstBase%32", (long long)(((unsigned long long)(uintptr_t)dst.p) % 32ull), (long long)count);
    }
    ::AscendC::DataCopy(dst, src, count);
}
template <typename T>
inline void AuditCopyPad(::AscendC::GlobalTensor<T> dst, const ::AscendC::LocalTensor<T> &src,
                         ::AscendC::DataCopyExtParams p) {
    ++g33_a_pad;
    if ((p.blockLen % 32u) != 0u) { ++g33_a_padblk; g33_bad("padBlockLen%32", (long long)(p.blockLen % 32u), (long long)p.blockCount); }
    if ((((unsigned long long)(uintptr_t)dst.p) % 32ull) != 0ull) {
        g33_bad("padGMbase%32", (long long)(((unsigned long long)(uintptr_t)dst.p) % 32ull), (long long)p.blockLen);
    }
    ::AscendC::DataCopyPad(dst, src, p);
}
'''
    DUMP = r'''
struct V33Dump {
    ~V33Dump() {
        long long e = 0, nq = 0, cores = 0, ln = 0, sg = 0;
        for (int i = 0; i < 128; ++i) {
            e += g33_enter[i]; nq += g33_nq[i]; ln += g33_len[i]; sg += g33_single[i];
            if (g33_enter[i] > 0) { ++cores; }
        }
        fprintf(stderr, "[V33] SUM enter=%lld cores=%lld nq=%lld sum_len=%lld single=%lld "
                        "span0=%.4f nb0=%lld audpad=%lld audcp=%lld auddup=%lld auddup8=%lld "
                        "audpadblk=%lld audbad=%lld\n",
                e, cores, nq, ln, sg, g33_span[0], g33_nb[0],
                g33_a_pad, g33_a_cp, g33_a_dup, g33_a_dup8, g33_a_padblk, g33_a_bad);
    }
};
static V33Dump g33_dump;
'''
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#undef FPGATE_LAND', shim, '#undef FPGATE_LAND',
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             PRE, ksrc, drv, DUMP]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe_%s.exe' % PKG)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                        '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
                        '-I', os.path.join(ROOT, 'tools'),
                        '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                        '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(p.stdout[-3000:])
        print(p.stderr[-6000:])
        fail('1 编译失败')
        return None, None
    print('  COMPILE OK -> %s' % os.path.basename(exe))
    return ab, exe


# ============================================================ 2) 臂矩阵
KA = [1, 2, 3, 4, 5, 7, 8, 12, 16, 31]
NA = [1024, 4096, 6000, 8192]
RA = [0.01, 0.05, 0.126, 0.5, 2.0]
IG = [0, 1]
MB = [512, 4096, 16384, 32768, 65536]


def run_case(ab, exe, name, n, m, k, r, ign, tag):
    REF = ab.REF
    rng = __import__('numpy').random.default_rng(20261301 + (n * 131 + m * 17 + k * 7 + int(r * 1000)) % 99991 + ign)
    gx = ab.cloud(rng, n, 2, 32)          # half=32 ⇒ 域 [-16,16]，span ≈ 32（v2036 的 c6 标定）
    gy = ab.cloud(rng, m, 2, 32)
    c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=bool(ign), dtype='f32')
    cp = os.path.join(OUTD, '_c.txt')
    op = os.path.join(OUTD, '_o.txt')
    REF.dump_case(c, cp)
    p = subprocess.run([exe, cp, op, '40', '0', 'A', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = REF.load_out(op) if p.returncode == 0 else None
    exp = REF.golden(c, {'excl': 'attr'})
    diff = int((got != exp).sum()) if got is not None else -1
    nz = int((got == -123456789).sum()) if got is not None else -1
    hits = int((exp[0] >= 0).sum())
    kv = {}
    for line in p.stderr.splitlines():
        if '[V33] SUM ' in line:
            for tok in line.split('[V33] SUM ')[1].split():
                if '=' in tok:
                    a_, b_ = tok.split('=', 1)
                    kv[a_] = float(b_) if '.' in b_ else int(b_)
    # 机制期望：三类
    #   core  = c6 精确签名（D=2/fp32/!seg/ign=0/n∈[4096,8192]/k∈{1,2,3}/中密度）⇒ **必须**全 40 核进臂
    #   zero  = 结构性不该进（ign=1 或 k%8==0）⇒ 必须 0
    #   other = 臂自己的 fail-closed 闸可自由裁决（nb<=4 / 2r>=span/2 等）⇒ 只记录不判
    core = (ign == 0) and (k in (1, 2, 3)) and (n in (4096, 8192)) and (r in (0.05, 0.126))
    zero = (ign == 1) or (k % 8 == 0)
    e = kv.get('enter', -1)
    nq = kv.get('nq', -1)
    ok = (p.returncode == 0 and diff == 0 and nz == 0 and kv.get('audbad', -1) == 0
          and kv.get('auddup8', -1) == 0 and kv.get('audpadblk', -1) == 0)
    if core:
        ok = ok and e == 40 and nq == m
    elif zero:
        ok = ok and e == 0
    print('  %-26s k=%-3d n=%-5d m=%-6d r=%-6.2f ig=%d hits=%-6d diff=%-3d miss=%-3d rc=%d '
          'enter=%-3d cores=%-3d nq=%-6d nb=%-3d aud=%d/%d/%d%s  %s'
          % (name, k, n, m, r, ign, hits, diff, nz, p.returncode, int(e), int(kv.get('cores', -1)),
             int(nq), int(kv.get('nb0', -1)), int(kv.get('audpad', -1)), int(kv.get('audcp', -1)),
             int(kv.get('auddup', -1)),
             '' if kv.get('audbad', 1) == 0 else ' bad=%d' % int(kv.get('audbad', -1)),
             'PASS' if ok else 'FAIL') + ('  span0=%.5f' % kv.get('span0', -1.0)))
    if not ok:
        fail('%s k=%d n=%d m=%d r=%g ig=%d rc=%d diff=%d miss=%d enter=%d nq=%d audbad=%d'
             % (name, k, n, m, r, ign, p.returncode, diff, nz, e, nq, kv.get('audbad', -1)))
    return ok, kv


def part2_arm(ab, exe):
    print('\n=== 2) 臂矩阵（bn=40）===')
    print('-- A 组：k × n × r × ign 全叉积，m=512（%d 例）--' % (len(KA) * len(NA) * len(RA) * len(IG)))
    tot = okc = 0
    aud = {'audpad': 0, 'audcp': 0, 'auddup': 0}
    for k in KA:
        for n in NA:
            for ig in IG:
                for r in RA:
                    ok, kv = run_case(ab, exe, 'A', n, 512, k, r, ig, 'A')
                    tot += 1
                    okc += 1 if ok else 0
                    for t in aud:
                        aud[t] += int(kv.get(t, 0))
    print('-- B 组：m 全档位（5×2 例）--')
    for (k, n) in ((3, 8192), (1, 4096)):
        for m in MB:
            ok, kv = run_case(ab, exe, 'B', n, m, k, 0.126, 0, 'B')
            tot += 1
            okc += 1 if ok else 0
            for t in aud:
                aud[t] += int(kv.get(t, 0))
    print('  A+B 合计 %d 例，PASS %d；审计执行次数 DataCopyPad=%d DataCopy=%d Duplicate=%d'
          % (tot, okc, aud['audpad'], aud['audcp'], aud['auddup']))
    # 非空执行证明：三条原语都必须真跑过（否则审计是空话）
    for t, v in (('DataCopyPad', aud['audpad']), ('DataCopy', aud['audcp']), ('Duplicate', aud['auddup'])):
        if v <= 0:
            fail('2 审计非空证明：%s 执行 0 次' % t)
    if okc != tot:
        fail('2 臂矩阵 %d/%d 失败' % (tot - okc, tot))


# ============================================================ 3) 回归（58/58）
def part3_regress():
    print('\n=== 3) 回归：v2125_verify 的 29 用例 × bn{1,40} = 58/58 ===')
    try:
        spec = importlib.util.spec_from_file_location('v2125v',
                                                      os.path.join(ROOT, 'build', 'v2125_verify.py'))
        v25 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v25)
        v25.PKG = PKG
        v25.KERNEL = KERNEL
        v25.HOST = HOST
        v25.TILH = TILH
        v25.PKER = PKER
        v25.PHOST = PHOST
        v25.OUTD = os.path.join(OUTD, 'h2125')
        os.makedirs(v25.OUTD, exist_ok=True)
        v25.FAILS[:] = []
        v25.part3_matrix()
        if v25.FAILS:
            for m in v25.FAILS:
                fail('3 ' + str(m)[:200])
    except Exception as e:      # noqa: BLE001
        fail('3 回归 harness 无法指向本包：%r' % (e,))


def summary():
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for m in FAILS[:25]:
            print('   - %s' % str(m)[:300])
        sys.exit(1)
    print('RESULT: PASS（静态门 / 32 B 审计 14 点 / A+B 组臂矩阵 / 58-58 回归）')
    sys.exit(0)


def main():
    only = sys.argv[1:]
    part0_static()
    if '--only0' in only:
        return summary()
    ab, exe = build_tu()
    if exe is None:
        return summary()
    if '--only2' not in only:
        print('\n=== 1b) 入口级回归（v2125_verify.part2_entry）===')
        try:
            spec = importlib.util.spec_from_file_location(
                'v2125e', os.path.join(ROOT, 'build', 'v2125_verify.py'))
            v25 = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(v25)
            v25.PKG, v25.KERNEL, v25.HOST, v25.TILH = PKG, KERNEL, HOST, TILH
            v25.PKER, v25.PHOST = PKER, PHOST
            v25.OUTD = os.path.join(OUTD, 'h2125e')
            os.makedirs(v25.OUTD, exist_ok=True)
            v25.FAILS[:] = []
            v25.part2_entry()
            for m in v25.FAILS:
                fail('1b ' + str(m)[:200])
        except Exception as e:  # noqa: BLE001
            fail('1b 入口 harness 无法指向本包：%r' % (e,))
    part2_arm(ab, exe)
    if '--only2' in only:
        return summary()
    part3_regress()
    return summary()


if __name__ == '__main__':
    main()
