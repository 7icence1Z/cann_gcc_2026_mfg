# -*- coding: utf-8 -*-
"""生成 ops/radius/v1691-wsprobe2 —— v1690-wsprobe 的 RTE 修正版（同实验设计，只换取址方式）。

血统：ops/radius/v1690-wsprobe
      （kernel 5B646E78ED084EF6798640A372CFBF89 / 135747 B，host CA77761E41F2CF2DCE99A7AAB8D5815F / 14769 B）
v1690 的判题读数（sid 6b08413685ad43bbe07d3d14）：c1~c6 Pass、c7 ACL 507015、c8 Skipped。
根因：写的是 `workspace` **裸形参**的偏移 0，而裸形参基址里含一段系统保留区 ⇒ 偏移 0 不是合法用户地址。

本脚本只读 v1690、只写新包；ops/radius/ 下任何既有文件一个字节都不动（二进制拷贝 + 定点补丁）。

唯一变量（相对 v1690，逐处给文件:行）：
  (a) op_host/radius.cpp   : ws[0] 加上 `platform.GetLibApiWorkSpaceSize()`（非零格才加，零格仍严格 0）
  (b) op_kernel/radius.cpp : 先 `GM_ADDR usr = GetUserWorkspace(workspace);`，再往 `usr` 写 4 个 int32

用法: python -X utf8 -B build/_mk1691_wsprobe2.py
"""
import difflib
import hashlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1690-wsprobe')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1691-wsprobe2')
FILES = [
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
    'op_host/radius.cpp',
]

# ------------------------------------------------------------------ host 补丁
# (a-1) v1690 里那句「这里**不加** GetLibApiWorkSpaceSize()」的论证已被 RTE 推翻，必须改掉：
HOST_C_OLD = (
    "        //   注意：这里**不加** `platform.GetLibApiWorkSpaceSize()`。加了就等于把一块未知常量\n"
    "        //     混进被测量里（那时 c7 实际申请的是 libApi + 4 MB，读出来的就不是 4 MB 的价）。\n"
)
HOST_C_NEW = """\
        //   ===== [v1691-wsprobe2 · 修正] 必须把系统保留区加进 ws[0] =====
        //   v1690 的原话「不加 GetLibApiWorkSpaceSize()」**已被判题机推翻**（sid 6b08413685ad43bbe07d3d14）：
        //   它 c1~c6（ws=0）全 Pass，c7（4 MB）ACL error 507015、c8 Skipped ⇒ 出错的是取址方式，
        //   不是「非零 workspace 不可用」。裸形参基址里有一段**系统保留区**，偏移 0 不是合法用户地址；
        //   规范写法必须**成对**（逐字抄同平台真实提交物 refs/others/code/op_host/linalg_pinv.cpp:43-44）：
        //       auto ws=context->GetWorkspaceSizes(1);
        //       ws[0]=platform.GetLibApiWorkSpaceSize()+pinv::RectWorkspaceFloats(...)*sizeof(float);
        //   kernel 侧对应 refs/others/code/op_kernel/linalg_pinv.cpp:194 `GM_ADDR work=GetUserWorkspace(workspace);`。
        //   ⇒ 本格申请量 = R + 用户字节，写点 = base + R + 偏移 ⇒ 落在用户区，且申请量覆盖得住。
        //   ⚠️ R = `GetLibApiWorkSpaceSize()` 的**真值未知**（本仓唯一线索 build/cube/REPORT.md:76
        //     「16 MB 级清零」，属上届机器，不是本判题机）⇒ 绝对申请量里混着一个未知常量。
        //     这不影响预登记斜率：R 在 c7'/c8' 两档里**完全一样** ⇒ 在 (Δ₄−Δ₂)/3.75 MB 里抵消。
        //     但**绝对 Δ₄ 因此是「4 MB 的价」的上界**，不许当纯 4 MB 读数（NOTES §4 写死）。
        //   零格（c1~c6）仍严格 `ws[0] = 0`：它们是对照格，一个字节都不许申请。
"""
HOST_V_OLD = "        currentWorkspace[0] = wsProbeBytes;\n"
HOST_V_NEW = """\
        // [v1691-wsprobe2 · 唯一变量 a] 与 refs 的 `ws[0]=platform.GetLibApiWorkSpaceSize()+<用户字节>`
        //   同一拼写；因为 GetLibApiWorkSpaceSize() 的返回类型（uint64_t）与 size_t 混写，
        //   这里显式 static_cast 到 size_t 再相加（纯类型卫生，不改变任何数值）。
        currentWorkspace[0] = (wsProbeBytes > 0)
                                ? (static_cast<size_t>(platform.GetLibApiWorkSpaceSize()) + wsProbeBytes)
                                : static_cast<size_t>(0);
"""

# ------------------------------------------------------------------ kernel 补丁
KSTART = "    // ===== [v1690-wsprobe · 本包唯一机制变量] 每核 1 字节 GM 标量写 =====\n"
KEND = ("    if (tiling_data.wsProbe != 0u) {\n"
        "        reinterpret_cast<__gm__ uint8_t *>(workspace)[0] = static_cast<uint8_t>(1u);\n"
        "    }\n")
KNEW = """\
    // ===== [v1691-wsprobe2 · 唯一变量 b] 往**用户区**写 4 个 int32 =====
    //   v1690（sid 6b08413685ad43bbe07d3d14）在 c7 上 ACL error 507015：它写的是 `workspace`
    //   **裸形参**的偏移 0，而裸形参基址里含一段系统保留区 R ⇒ 偏移 0 不是合法用户地址。
    //   取址必须与 host 的 `ws[0] = R + 用户字节` 成对（逐字来自同平台真实提交物）：
    //     host   refs/others/code/op_host/linalg_pinv.cpp:43-44
    //              auto ws=context->GetWorkspaceSizes(1);
    //              ws[0]=platform.GetLibApiWorkSpaceSize()+pinv::RectWorkspaceFloats(...)*sizeof(float);
    //     kernel refs/others/code/op_kernel/linalg_pinv.cpp:194
    //              GM_ADDR work=GetUserWorkspace(workspace);
    //   反面证据在同一文件 :203-204：走「ws[0]=0」分支时它写 `GM_ADDR work=nullptr;`
    //   （绝不从裸形参取地址）⇒ 零 workspace 的格子必须**根本不解引用**。本包仍由 wsProbe 门住。
    //   符号来源：`GetUserWorkspace` 在 `kernel_operator.h`（本文件 L41 已 include）里，且本文件
    //   L47 有 `using namespace AscendC;` ⇒ 与 refs :194 一样**不加限定名**（`AscendC::` 前缀）。
    //   写量与形态：4 条 **int32 标量存**，相对 usr 偏移 0 / 32 / 64 / 96 B（每条各落在不同的
    //     32 B 粒度首字上）。不用任何向量 API / `DataCopy` ⇒ AGENTS §4.1 的「向量写按 32 B 圆整、
    //     不退 calCount」这条**不适用**；标量 GM 存的最小单元就是 4 B，而 `reinterpret_cast<__gm__ T*>`
    //     标量存（`RadiusPut` 的 `o0[s] = vi;`）在本仓每一发 8/8 Pass 里都在跑。
    //   4 B 对齐：`usr` = GM 基址 + R，基址与 R 都是字节级大对齐量 ⇒ int32 取址合法；refs :195
    //     `GM_ADDR status=work+pinv_dsl::WorkFloats(...)*sizeof(float);` 直接把 `work` 当 float 数组用，
    //     说明「用户区基址至少 4 B 对齐」是这条 API 的既有前提。
    //   `volatile`：编译器不许删、不许并、不许挪到判断之前 ⇒ 这 4 条存**必然发出**（否则「申请了多大」
    //     与「真碰过」脱钩，量到的就不是一块真 buffer 的价）。写的值是常量，不来自任何输入。
    //   20 个核写**同一地址同一值** ⇒ 无数据竞争（题面不读这块内存）；代价里含官方点名的
    //     「同地址访问冲突」项，但它在 c7'/c8' 完全相同 ⇒ 在预登记斜率里抵消（NOTES §4）。
    //   **不读回、不参与任何判断 ⇒ 输出逐字节不变**（CORE 段逐字节相同，见 build/_v1691_verify.py）。
    if (tiling_data.wsProbe != 0u) {
        GM_ADDR usr = GetUserWorkspace(workspace);
        __gm__ volatile int32_t *wsv = reinterpret_cast<__gm__ volatile int32_t *>(usr);
        wsv[0] = 0x16910001;
        wsv[8] = 0x16910001;
        wsv[16] = 0x16910001;
        wsv[24] = 0x16910001;
    }
"""


def read(p):
    with open(p, 'rb') as f:
        return f.read()


def write(p, b):
    with open(p, 'wb') as f:
        f.write(b)


def patch_text(path, old, new, label):
    raw = read(path)
    txt = raw.decode('utf-8')
    n = txt.count(old)
    if n != 1:
        raise SystemExit('锚点不唯一/不存在: %s (%d)' % (label, n))
    out = txt.replace(old, new)
    write(path, out.encode('utf-8'))
    print('  补丁 %-24s %+d B' % (label, len(out.encode('utf-8')) - len(raw)))


def patch_kernel(path):
    raw = read(path)
    txt = raw.decode('utf-8')
    if txt.count(KSTART) != 1:
        raise SystemExit('kernel 起点锚点不唯一 (%d)' % txt.count(KSTART))
    if txt.count(KEND) != 1:
        raise SystemExit('kernel 终点锚点不唯一 (%d)' % txt.count(KEND))
    i = txt.index(KSTART)
    j = txt.index(KEND) + len(KEND)
    if not (i < j):
        raise SystemExit('kernel 锚点顺序错')
    out = txt[:i] + KNEW + txt[j:]
    write(path, out.encode('utf-8'))
    print('  补丁 %-24s %+d B（被替换的原块 %d B）'
          % ('op_kernel/radius.cpp', len(out.encode('utf-8')) - len(raw), j - i))


def main():
    if os.path.exists(DST):
        raise SystemExit('目标已存在，拒绝覆盖: %s' % DST)
    for sub in ('op_host', 'op_kernel'):
        os.makedirs(os.path.join(DST, sub))
    for rel in FILES:
        src = os.path.join(SRC, rel)
        dst = os.path.join(DST, rel)
        write(dst, read(src))                      # 二进制拷贝 ⇒ 换行一个字节不改
        print('  拷贝 %-30s %d B' % (rel, os.path.getsize(dst)))

    print('打补丁：')
    patch_text(os.path.join(DST, 'op_host/radius.cpp'), HOST_C_OLD, HOST_C_NEW, 'host 注释(被推翻的那段)')
    patch_text(os.path.join(DST, 'op_host/radius.cpp'), HOST_V_OLD, HOST_V_NEW, 'host ws[0] 取值')
    patch_kernel(os.path.join(DST, 'op_kernel/radius.cpp'))

    print('\n体检：')
    tot = 0
    for rel in FILES:
        p = os.path.join(DST, rel)
        b = read(p)
        tot += len(b)
        crlf = b.count(b'\r\n')
        cr = b.count(b'\r') - crlf
        print('  %-30s %7d B  CRLF=%d 裸CR=%d  md5=%s'
              % (rel, len(b), crlf, cr, hashlib.md5(b).hexdigest().upper()))
        if crlf or cr:
            raise SystemExit('换行不干净: %s' % rel)
    print('  4 文件合计 %d B（门限 390 KB = 399360 B，余 %d B）' % (tot, 399360 - tot))
    if tot >= 390 * 1024:
        raise SystemExit('超 390 KB')

    print('\n相对血统 v1690 的逐文件差异行数：')
    for rel in FILES:
        a = read(os.path.join(SRC, rel)).decode('utf-8').split('\n')
        b = read(os.path.join(DST, rel)).decode('utf-8').split('\n')
        add = dele = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag in ('replace', 'insert'):
                add += j2 - j1
            if tag in ('replace', 'delete'):
                dele += i2 - i1
        print('  %-30s 新增/改 %d 行  删除 %d 行' % (rel, add, dele))
    return 0


sys.exit(main())
