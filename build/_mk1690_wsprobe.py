# -*- coding: utf-8 -*-
"""生成 ops/radius/v1690-wsprobe —— workspace_bytes 价格的同发差分度量包。

血统：ops/radius/v940-c2vec（kernel md5 3FDCDA816CE866E4E122719D2524F237, 134063 B）。
本脚本只读基线包、只写新包，绝不改动 ops/radius/ 下任何既有文件。

唯一变量 = 两处：
  (a) op_host/radius.cpp：workspace[0] 逐 shape 取值（0 / 4 MB / 256 KB）
  (b) op_kernel/radius.cpp：入口里每核 1 字节标量 GM 写（不读回、不进计算）
另加一个纯 ABI 追加字段 op_kernel/radius_tiling.h: wsProbe（0/1），让 kernel 知道
「本格到底申请过没有」，从而 0 字节的格子**根本不碰** workspace。

用法: python -X utf8 -B build/_mk1690_wsprobe.py
"""
import hashlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1690-wsprobe')
FILES = [
    ('op_kernel/radius.cpp', 'op_kernel/radius.cpp'),
    ('op_kernel/radius_tiling.h', 'op_kernel/radius_tiling.h'),
    ('op_kernel/tiling_key_radius.h', 'op_kernel/tiling_key_radius.h'),
    ('op_host/radius.cpp', 'op_host/radius.cpp'),
]

# ---------------------------------------------------------------- 补丁正文
HOST_OLD = (
    "        // workspace 严格 0：本算子所有跨核通信为零，输出按查询定槽位、各核写各核的区间\n"
    "        size_t *currentWorkspace = context->GetWorkspaceSizes(1);\n"
    "        currentWorkspace[0] = 0;\n"
)
HOST_NEW = """\
        // ===== [v1690-wsprobe · 本包唯一机制变量] workspace_bytes 逐 shape 取值 =====
        //   被检验的断言：`AGENTS.md` §3 ②「workspace_bytes 严格 = 0，否则实测 +920~1020 µs」。
        //   那组数**从未被测过**（台账里的 `v1615-ws4k` 只有未发的壳）⇒ 本包做成一次
        //   **同发内差分实验**：判题一次跑 8 个用例、host 可以逐 shape 给不同大小，于是
        //     c7 = 4 MB、c8 = 256 KB，而 c1/c2 与 ms 四格（c3~c6）一律 0 当同窗口对照。
        //   逐格判据（**全部来自 shape，不看用例序号**）：
        //     `wide_axis`（本文件 L148 `const bool wide_axis = ...`）= (n >= 8192) || (m*k >= 65536)
        //     ⇒ 正是 ms 四格 c3/c4/c5/c6
        //     ⇒ `!wide_axis` = {c1, c2, c7, c8}。两条独立判据同时指向这个集合（n<8192 且
        //       m*k <= 2400），与 `AGENTS.md` §0.3 普查逐格一致 ⇒ 判据不是拟合出来的。
        //     其中 fp32 = {c1, c2} ⇒ 0；fp16 = {c7, c8} ⇒ 再按 d 分：
        //       d == 3 → c7 = 4 MB；d == 2 → c8 = 256 KB。
        //   ⚠️ 这是**形状推断**，不是平台回的用例号：普查若错，就会是别的格拿到这个大小
        //     （反证判据：ms 四格挪动 > 2% ⇒ 本表作废，见 NOTES.md）。
        //   为什么正好 4 MB / 256 KB：c4 的空间索引（CSR 桶表）需 ≈3.3 MB（824k 项）、
        //     c6 ≈1.4 MB（344k 项）⇒ 4 MB 覆盖最大需求；256 KB 给出第二个点，
        //     从而把「任何非 0 workspace 的固定代价」与「每 MB 的边际代价」分开。
        //   注意：这里**不加** `platform.GetLibApiWorkSpaceSize()`。加了就等于把一块未知常量
        //     混进被测量里（那时 c7 实际申请的是 libApi + 4 MB，读出来的就不是 4 MB 的价）。
        size_t wsProbeBytes = 0;
        if (!wide_axis && (dtype_x == ge::DT_FLOAT16)) {
            wsProbeBytes = (d >= 3) ? (static_cast<size_t>(4) * 1024 * 1024)
                                    : (static_cast<size_t>(256) * 1024);
        }
        // 以下两行保持原语义：「所有跨核通信为零，输出按查询定槽位、各核写各核的区间」
        size_t *currentWorkspace = context->GetWorkspaceSizes(1);
        currentWorkspace[0] = wsProbeBytes;
        // kernel 侧只认这个 0/1 位，绝不靠 `workspace != nullptr` 猜（0 字节时框架给什么都有可能）
        tiling->wsProbe = (wsProbeBytes > 0) ? 1u : 0u;
"""

KDECL_OLD = """\
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
"""
KDECL_NEW = """\
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    // ===== [v1690-wsprobe · 本包唯一机制变量] 每核 1 字节 GM 标量写 =====
    //   目的只有一个：让 host 申请的那块 workspace **真的被碰到一次**，否则「申请了没人用」
    //   的大小可能被优化掉/不落地，量到的就不是一块真 buffer 的价。
    //   * 指针来源：这一版 kernel 把 workspace 作为 `__global__` 入口的第 6 个形参直接给出
    //     （见下方签名 `radius(..., GM_ADDR workspace, GM_ADDR tiling)`，本包**不改签名**），
    //     v940 原本就在此处用 `(void)workspace;` 把它丢掉。本包**不调 `GetUserWorkspace`**：
    //     那个 API 会加一个我们没在 `ws[0]` 里预算的 RESERVED 偏移（refs 里的 pinv 是
    //     `ws[0] = GetLibApiWorkSpaceSize() + 用户字节` 配套使用的），照抄它会让写点落到
    //     申请区之外 ⇒ 越界。裸形参在「RESERVED 存在」与「不存在」两种实现下都落在申请区内。
    //   * 只写偏移 0、只写 1 字节、只写常量 1：全部核写同一地址同一值 ⇒ 无竞争；最小申请
    //     256 KB ⇒ 1 字节落在头部。**不读回、不参与任何判断 ⇒ 输出逐字节不变。**
    //   * 32 B 写粒度（AGENTS §4.1）约束的是**向量写 / `DataCopy`**（按 32 B 落盘、不按
    //     calCount 截断）；这里是标量 GM 存，与 `RadiusPut` 的 `o0[s] = vi;` 同一形态
    //     （该形态在本仓每一发 8/8 Pass 里都在跑），落 1 个字节，不受该粒度约束。
    if (tiling_data.wsProbe != 0u) {
        reinterpret_cast<__gm__ uint8_t *>(workspace)[0] = static_cast<uint8_t>(1u);
    }
"""

TH_OLD = """\
    uint32_t qblk;
};
"""
TH_NEW = """\
    uint32_t qblk;
    // [v1690-wsprobe] 本格是否申请过 workspace（1 = 申请过，kernel 才去写那 1 个字节）。
    //   追加在末尾 ⇒ ABI 前缀与 v940 逐字节一致（本仓纪律：加字段一律追加）。
    uint32_t wsProbe;
};
"""


def patch(path, old, new, label):
    raw = open(path, 'rb').read()
    txt = raw.decode('utf-8')
    if txt.count(old) != 1:
        raise SystemExit('补丁锚点不唯一/不存在: %s (%d)' % (label, txt.count(old)))
    out = txt.replace(old, new)
    with open(path, 'wb') as f:
        f.write(out.encode('utf-8'))
    print('  补丁 %-34s +%d B' % (label, len(out.encode('utf-8')) - len(raw)))


def main():
    if os.path.exists(DST):
        raise SystemExit('目标已存在，拒绝覆盖: %s' % DST)
    for sub in ('op_host', 'op_kernel'):
        os.makedirs(os.path.join(DST, sub))
    for s, d in FILES:
        src = os.path.join(SRC, s)
        dst = os.path.join(DST, d)
        with open(src, 'rb') as fi, open(dst, 'wb') as fo:   # 二进制拷贝 ⇒ 换行一个字节不改
            fo.write(fi.read())
        print('  拷贝 %-30s %d B' % (d, os.path.getsize(dst)))

    print('打补丁：')
    patch(os.path.join(DST, 'op_host/radius.cpp'), HOST_OLD, HOST_NEW, 'op_host/radius.cpp')
    patch(os.path.join(DST, 'op_kernel/radius.cpp'), KDECL_OLD, KDECL_NEW, 'op_kernel/radius.cpp')
    patch(os.path.join(DST, 'op_kernel/radius_tiling.h'), TH_OLD, TH_NEW, 'op_kernel/radius_tiling.h')

    print('\n体检：')
    tot = 0
    for s, d in FILES:
        p = os.path.join(DST, d)
        b = open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        cr = b.count(b'\r') - crlf
        h = hashlib.md5(b).hexdigest().upper()
        print('  %-30s %7d B  CRLF=%d 裸CR=%d  md5=%s' % (d, len(b), crlf, cr, h))
        if crlf or cr:
            raise SystemExit('换行不干净: %s' % d)
    print('  4 文件合计 %d B（门限 390 KB = 399360 B）' % tot)
    if tot >= 390 * 1024:
        raise SystemExit('超 390 KB')
    # 与基线的逐文件差异行数（应该只有上面三处）
    import difflib
    for s, d in FILES:
        a = open(os.path.join(SRC, s), encoding='utf-8').read().split('\n')
        b = open(os.path.join(DST, d), encoding='utf-8').read().split('\n')
        add = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag in ('replace', 'insert'):
                add += j2 - j1
        print('  差异 %-30s 新增/改 %d 行' % (d, add))
    return 0


sys.exit(main())
