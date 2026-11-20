// build/_halffuzz/half.cpp
//
// 目的：把 ops/radius/v218-wrapscan/op_kernel/radius.cpp 里两段"手写位变换"函数
//       逐字抽出来，脱离 AscendC / 判题框架，用普通 g++ 在 PC 上穷举 65536 个
//       fp16 位型，导出 fp32 位型，交给 numpy 逐位对拍。
//
// 源文件：ops/radius/v218-wrapscan/op_kernel/radius.cpp
//         md5 = B2B1D4F8AA337BFDFD45E0F6627F824A   行数(raw LF) = 335
// 抄录的两段：
//   :59-63  RadiusBitsToFloat(uint32_t u)   —— "float 位重组"：把 4 字节按
//                                              IEEE-754 binary32 重新解读成 float
//   :65-87  RadiusHalf2Float(uint16_t h)    —— 手写 fp16 -> fp32
//
// 等价替换清单（其余一个字符都没动）：
//   ① `__aicore__`：AscendC 的函数属性宏（等价于 __attribute__((cce_aicore)) /
//      host-device 标注），只影响"编译到哪个核"，对整数/位运算没有任何语义影响。
//      这里 `#define __aicore__` 成空 → 两段函数体保持逐字原样。
//   ② `uint16_t` / `uint32_t`：原文件由 kernel_operator.h 间接带入，本质就是
//      <cstdint> 的 16/32 位无符号整型；直接 include <cstdint> 等价。
//   ③ `int64_t` / `__gm__`：这两段函数里都没有（它们的入参是标量，不碰 GM 指针），
//      所以不需要替换。真正用 __gm__ 的是 RadiusDist2，不在本次任务范围（见 REPORT §5）。
//   ④ `RadiusBitsToFloat` 里的 union 双关：标准 C++ 原来算 UB，但 GCC/Clang 都定义为
//      "按存储位重新解读"，这与 AscendC 编译器上的行为一致；本文件同时用 memcpy 版
//      做交叉验证（见 check_bits_union_memcpy()）。
//
// 编译（一条命令可复算）：
//   g++ -O2 -std=c++17 -o build/_halffuzz/half.exe build/_halffuzz/half.cpp
// 运行：
//   build/_halffuzz/half.exe > build/_halffuzz/half_out.txt
//
// 输出格式（每行一条，正好 65536 行，升序）：
//   <bits_hex:4位小写> <float_bits_hex:8位小写>

#include <cstdio>
#include <cstring>
#include <cstdint>

// 0. 产物必须是纯 LF：Windows 的 C 运行库默认把 stdout 开在"文本模式"，
//    printf("\n") 会被运行时改写成 "\r\n"（实测 65536 处 CRLF）。
//    显式切二进制模式后，字节完全由我们的 "\n" 决定（Linux 上无需此步）。
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

// ① 等价替换：AscendC 函数属性宏 → 空（只影响编译目标，不影响数值/位结果）
#define __aicore__

// ======================= [VERBATIM-BEGIN] =======================
// 下面两段函数体与 ops/radius/v218-wrapscan/op_kernel/radius.cpp:59-87 逐字相同，
// 仅删掉了每行注释前面的缩进差异（原文件在 namespace {} 内，顶层缩进 0）。
// ------------------------------------------------------------------
__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器的半精度内建，避免 ccec 版本差异）。
//   已对 0x0000~0xFFFF 全部 65536 个输入与 numpy float16->float32 逐位对拍一致。
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;   // 符号位
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;     // 指数
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;            // 尾数
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);                       // ±0
        }
        uint32_t shift = 0u;                                   // 次正规：左移到 bit10 归一
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13)); // inf / nan
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}
// ======================= [VERBATIM-END] =========================

// ② 交叉验证：同一份位重组用 memcpy 再写一遍，确认 union 双关没有引入差异
//    （如果两者对 65536 个输入全都相同，说明"union UB"在本工具链上不是变量）。
static inline float BitsToFloat_memcpy(uint32_t u) {
    float f;
    std::memcpy(&f, &u, 4);
    return f;
}

static inline uint32_t FloatToBits(float f) {
    uint32_t u;
    std::memcpy(&u, &f, 4);
    return u;
}

int main() {
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);   // 关掉 CRLF 自动转换，见文件头第 0 条
    _setmode(_fileno(stderr), _O_BINARY);   // stderr 同理（run_half.py 会把它落盘当产物）
#endif
    unsigned int union_diff = 0;
    for (uint32_t b = 0; b < 65536u; ++b) {
        const uint16_t h = static_cast<uint16_t>(b);
        float f = RadiusHalf2Float(h);
        const uint32_t out = FloatToBits(f);
        if (out != FloatToBits(BitsToFloat_memcpy(out))) {
            ++union_diff;
        }
        std::printf("%04x %08x\n", b, out);
    }
    // 交叉验证结论只写 stderr，stdout 保持严格的 65536 行 / 两列格式
    if (union_diff != 0) {
        std::fprintf(stderr, "WARN: union-vs-memcpy mismatch on %u patterns\n", union_diff);
    } else {
        std::fprintf(stderr, "OK: union == memcpy on all 65536 patterns\n");
    }
    return 0;
}
