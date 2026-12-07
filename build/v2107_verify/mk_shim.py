# -*- coding: utf-8 -*-
"""生成 build/v2107_verify/shim_us4.h = 冻结区 shim2dt.h 的**只加不改**私有副本。

## 为什么非加不可（这是本目录最重要的一条发现）

build/research/2dtile/shim2dt.h（冻结区，一字未动）**缺 5 个父系 v2045+ 已在用的 API**：
HardEvent::MTE2_S / Sort32 / MrgSort / MrgSortSrcList / Cast(float <- int32_t)。
后果：**v2104（乃至 v2105/v2106/v2107）在本机根本编不过**
  ==> python -B build/_suite_vec.py <包名>（29 用例）与 build/v1032_pc.py 在这条血统上
      **连二进制都产不出来**（对照实验见 _probe_compile.py：父包 31 条 error、本包同样 31 条，
      逐条同一个名字）。所以本包**不能**声称"29 例全绿"，只能声称本目录这套薄路径对拍。

## 追加部分的三级语义强度（逐条标注，不许混用）

  ***  Cast(int32->float)  **真语义**：逐元素 (float) 转换（本包不需要它，但排池臂需要它才能编过）。
  ***  HardEvent::MTE2_S / S_MTE2  **只是枚举值**：SetFlag/WaitFlag 在桩里本就只计数，语义面为零。
  -    Sort32 / MrgSort / MrgSortSrcList  **fail-closed 桩**：只满足类型检查，
       一被执行就 fprintf(stderr, "SHIM-UNIMPL ...") 并 abort()。
       ==> 任何用例只要走到"排池/4 路归并"那条臂，读数会**当场炸**而不是静默给出错数
           （AGENTS 5-6 / v2018 的 fail-closed 纪律）。
       该臂属父包 CSR/cells 支，本包 8 个判题形状（c1/c7 = D=3 单批 n=448 m=75）不进它。
"""
import hashlib
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DST = os.path.join(HERE, 'shim_us4.h')
ANCHOR = '}  // namespace AscendC'

PATCH = r'''
// ==================== [v2107_verify 追加桩，见 mk_shim.py 顶部说明] ====================
//  1 Cast(int32_t -> float)：**真语义**（v2045 的排池臂 Cast(u.dd, sramp, ...) 需要它）
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count) {
    ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}

//  2 Sort32 / MrgSort / MrgSortSrcList：**fail-closed 桩**（只过类型检查，执行即 abort）
[[noreturn]] inline void ShimUnimplSort(const char *what) {
    std::fprintf(stderr,
                 "SHIM-UNIMPL %s 被调用：build/v2107_verify/shim_us4.h 不实现排池/归并排序，\n"
                 "该臂的语义在本机**未验证**（fail-closed，见 mk_shim.py）。\n", what);
    std::fflush(stderr);
    std::abort();
}

inline void Sort32(LocalTensor<float>, const LocalTensor<float> &, const LocalTensor<uint32_t> &,
                   int32_t) {
    ShimUnimplSort("Sort32");
}

template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> q0, q1, q2, q3;
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d)
        : q0(a), q1(b), q2(c), q3(d) {}
};

// 真机签名（逐字对照父系 v2041 的调用点）：elementCountList 是**四路各自的元素数**，
// sortedNum 是**输出**（每路贡献了多少）。这里只保留形状，不实现归并。
template <typename T, bool EXHAUST>
inline void MrgSort(LocalTensor<T>, const MrgSortSrcList<T> &, const uint16_t *,
                    uint32_t *, uint16_t, uint16_t) {
    ShimUnimplSort("MrgSort");
}
// ==================== [/v2107_verify 追加桩] ====================
'''


def main():
    with io.open(SRC, encoding='utf-8') as f:
        txt = f.read()
    if ANCHOR not in txt:
        raise SystemExit('锚点找不到：%s' % ANCHOR)
    if txt.count(ANCHOR) != 1:
        raise SystemExit('锚点出现 %d 次（期望 1）' % txt.count(ANCHOR))
    if 'ShimUnimplSort' in txt:
        raise SystemExit('源里已有 ShimUnimplSort，不允许（避免重复追加）')
    old_enum = ('enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, '
                'V_S = 4, S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8 };')
    if old_enum not in txt:
        raise SystemExit('HardEvent 枚举文本与预期不符，先核对再改')
    new_enum = old_enum[:-3] + ', MTE2_S = 9, S_MTE2 = 10 }' + ';'
    txt = txt.replace(old_enum, new_enum, 1)
    txt = txt.replace(ANCHOR, PATCH + '\n' + ANCHOR, 1)
    assert chr(13) not in txt
    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    def h(p):
        return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()
    print('源  %s  %d B  md5 %s' % (os.path.basename(SRC), os.path.getsize(SRC), h(SRC)))
    print('出  %s  %d B  md5 %s' % (os.path.basename(DST), os.path.getsize(DST), h(DST)))
    print('RESULT: OK')


main()
