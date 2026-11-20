# -*- coding: utf-8 -*-
"""v241-bf16 造包脚本（bf16build 私有，可复现）。

从 ops/radius/v218-wrapscan 拷贝 8 个上传文件，然后做 4 处改动：
  1) op_kernel/radius_tiling.h  末尾追加 uint32_t dt;
  2) op_host/radius.cpp         写 tiling->dt；OpDef 的 dtype/format 列表补 bf16（5 个参数全部 3 项）
  3) op_kernel/radius.cpp       解码三态（0=f32 / 1=f16 / 2=bf16），模板参数 bool FP16 -> uint32_t DT
  4) op_kernel/tiling_key_radius.h  DT_X 轴补 C_DT_BF16（DECL 与 SEL 两处）
全部写入走 io.open(newline='\n')；每个替换都断言"恰好命中 1 次"。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v241-bf16')

UPLOAD8 = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit('[%s] 期望命中 1 次，实际 %d 次' % (tag, n))
    return text.replace(old, new, 1)


def crlf_count(p):
    with io.open(p, 'rb') as f:
        return f.read().count(b'\r\n')


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def main():
    if not os.path.isdir(SRC):
        raise SystemExit('缺底座 %s' % SRC)
    for rel in UPLOAD8:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
        # 行尾统一成 LF：底座里 op_host/CMakeLists.txt 自带 24 处 CRLF（A6 只查 4 个主文件，故当年没报）。
        #   本包按"新写文件一律 LF"的纪律顺手规整；纯行尾变化，非语义。
        with io.open(d, 'rb') as f:
            raw = f.read()
        fixed = raw.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
        if fixed != raw:
            with io.open(d, 'wb') as f:
                f.write(fixed)
            print('normalized CRLF -> LF: %s' % rel)

    # ---------------- 1) radius_tiling.h ----------------
    p = os.path.join(DST, 'op_kernel/radius_tiling.h')
    t = rd(p)
    t = sub1(t, '''    float r2;           // r * r（float32）
    float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
};''', '''    float r2;           // r * r（float32）
    float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
    // [v241] 输入 dtype 三态：0 = float32, 1 = float16, 2 = bfloat16。
    //   ★ 追加在末尾（isFp16 保留不动 ⇒ 旧 host / 旧本地驱动的布局与语义逐位不变）。
    //   ★ dt == 1 ⇔ isFp16 == 1（host 侧两行同源）；kernel 只按 dt 分派解码路径。
    uint32_t dt;
};''', 'tiling.h')
    wr(p, t)

    # ---------------- 2) op_host/radius.cpp ----------------
    p = os.path.join(DST, 'op_host/radius.cpp')
    t = rd(p)
    t = sub1(t, '''        tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
''', '''        tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
        // [v241] dtype 三态（0 = f32, 1 = f16, 2 = bf16）。与上一行同源 ⇒ dt == 1 ⇔ isFp16 == 1。
        //   ★ 必须在 OpDef 里登记 DT_BFLOAT16，否则 bf16 输入根本进不到这一行。
        tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u);
''', 'host-dt')
    # x / y：DataType 与 Format 同时加到 3 项
    t = sub1(t, '''            this->Input("x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});''',
             '''            // [v241] 每个参数的类型/格式列表 = "支持的数据类型组合表"，同一列对应同一种组合。
            //   x/y 追加 bf16 ⇒ 其余 3 个参数（ptr_x/ptr_y/out）也必须补到 3 项，否则组合表长度不一致。
            this->Input("x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BFLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});''', 'host-x')
    t = sub1(t, '''            this->Input("y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});''',
             '''            this->Input("y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BFLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});''', 'host-y')
    t = sub1(t, '''            this->Input("ptr_x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});''',
             '''            this->Input("ptr_x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});''', 'host-px')
    t = sub1(t, '''            this->Input("ptr_y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});''',
             '''            this->Input("ptr_y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});''', 'host-py')
    t = sub1(t, '''            this->Output("out")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});''',
             '''            this->Output("out")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});''', 'host-out')
    wr(p, t)

    # ---------------- 3) tiling_key_radius.h ----------------
    p = os.path.join(DST, 'op_kernel/tiling_key_radius.h')
    t = rd(p)
    t = sub1(t, 'ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),',
             'ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16, C_DT_BF16),', 'tpl-decl')
    t = sub1(t, 'ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),',
             'ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16, C_DT_BF16),', 'tpl-sel')
    wr(p, t)

    # ---------------- 4) op_kernel/radius.cpp ----------------
    p = os.path.join(DST, 'op_kernel/radius.cpp')
    t = rd(p)
    # 4a) bf16 解码器（放在 RadiusHalf2Float 之后、RadiusDist2 之前）
    t = sub1(t, '''    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}
''', '''    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// [v241] bf16 -> fp32：bf16 就是 fp32 的**高 16 位**（fp32 -> bf16 的舍入由框架/golden 侧完成）。
//   零扩展成 uint32 再左移 16 位即得 fp32 位型 —— 无舍入、无次正规处理、无循环。
//   ★ 必须先 static_cast<uint32_t> 零扩展；有符号扩展会污染符号位以外的指数高位。
__aicore__ inline float RadiusBf16ToFloat(uint16_t h) {
    return RadiusBitsToFloat(static_cast<uint32_t>(h) << 16);
}
''', 'bf16-helper')
    # 4b) RadiusDist2：模板参数 bool -> 三态，加 bf16 分支
    t = sub1(t, '''// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {''', '''// 一对点的平方距离。DD 与 DT 都是编译期常量 ⇒ 内层没有任何运行期分支。
// [v241] 第二维从 bool FP16 扩成三态 uint32_t DT（0 = f32, 1 = f16, 2 = bf16）。
//   旧的 true/false 实参仍按 1/0 解释 ⇒ RadiusRunRange<DD, true/false> 逐位不变（本地驱动兼容）。
template <int DD, uint32_t DT>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (DT == 1u) {''', 'dist2-sig')
    t = sub1(t, '''        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;''', '''        return d2;
    }
    if (DT == 2u) {
        // bf16：2 字节/元素，步长与 fp16 相同，只是位域含义不同（fp32 高 16 位）。
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusBf16ToFloat(p[0]) - y0;
        float a1 = RadiusBf16ToFloat(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusBf16ToFloat(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;''', 'dist2-bf16')
    # 4c) RadiusScanQuery 与 4 处 RadiusDist2 调用
    t = sub1(t, '''template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(''',
             '''template <int DD, uint32_t DT>
__aicore__ inline void RadiusScanQuery(''', 'scan-sig')
    if t.count('RadiusDist2<DD, FP16>') != 5:
        raise SystemExit('RadiusDist2<DD, FP16> 期望 5 处，实际 %d' % t.count('RadiusDist2<DD, FP16>'))
    t = t.replace('RadiusDist2<DD, FP16>', 'RadiusDist2<DD, DT>')
    # 4d) RadiusRunRange：签名 + y 行解码三态 + 调用
    t = sub1(t, '''template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {''',
             '''template <int DD, uint32_t DT>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {''', 'run-sig')
    t = sub1(t, '''        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {''', '''        if (DT == 1u) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else if (DT == 2u) {
            __gm__ uint16_t *yb16 = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusBf16ToFloat(yb16[0]);
            y1 = RadiusBf16ToFloat(yb16[1]);
            if (DD == 3) { y2 = RadiusBf16ToFloat(yb16[2]); }
        } else {''', 'run-ydecode')
    t = sub1(t, 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb,',
             'RadiusScanQuery<DD, DT>(i, xb, xe, yb,', 'run-call')
    # 4e) Process：两态 -> 三态
    t = sub1(t, '''    const bool fp16 = (td_.isFp16 != 0u);
    const bool d3 = (td_.d == 3u);
    if (fp16) {
        if (d3) { RadiusRunRange<3, true>(args_); } else { RadiusRunRange<2, true>(args_); }
    } else {
        if (d3) { RadiusRunRange<3, false>(args_); } else { RadiusRunRange<2, false>(args_); }
    }''', '''    // [v241] dtype 三态分派：0 = f32, 1 = f16, 2 = bf16（td_.dt 由 host 写入）。
    //   向后兼容：老 host 只写 isFp16（dt 恒 0）时按 isFp16 还原 f16；未知值一律退回 f32 原路径。
    uint32_t dt = td_.dt;
    if (dt == 0u && td_.isFp16 != 0u) {
        dt = 1u;
    }
    if (dt > 2u) {
        dt = 0u;
    }
    const bool d3 = (td_.d == 3u);
    if (dt == 2u) {
        if (d3) { RadiusRunRange<3, 2u>(args_); } else { RadiusRunRange<2, 2u>(args_); }
    } else if (dt == 1u) {
        if (d3) { RadiusRunRange<3, 1u>(args_); } else { RadiusRunRange<2, 1u>(args_); }
    } else {
        if (d3) { RadiusRunRange<3, 0u>(args_); } else { RadiusRunRange<2, 0u>(args_); }
    }''', 'process-dispatch')
    if ('if (FP16)' in t) or ('bool FP16>' in t) or ('FP16>(i, xb' in t):
        raise SystemExit('kernel 里仍有 FP16 代码残留（注释里的历史说明不算）')
    wr(p, t)

    # ---------------- 体检 ----------------
    print('== 文件 / CRLF / md5 / bytes ==')
    total = 0
    for rel in UPLOAD8:
        p = os.path.join(DST, rel)
        c = crlf_count(p)
        b = os.path.getsize(p)
        total += b
        print('%-32s CRLF=%d %8d B  %s' % (rel, c, b, md5(p)))
    print('8 文件合计 = %d B' % total)
    bad = [rel for rel in UPLOAD8 if crlf_count(os.path.join(DST, rel)) != 0]
    if bad:
        raise SystemExit('CRLF 非 0: %s' % bad)
    print('OK: 8 个上传文件全部 LF，CRLF=0')


if __name__ == '__main__':
    main()
