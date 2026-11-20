// hypmatrix：用例文件 IO（模拟器可执行体与 python 驱动共享的唯一格式）
//
// 一行一条用例，全部空白分隔：
//   tag  N M D K ign fp16 rbits bx by  px[0..bx]  py[0..by]  XHEX  YHEX
//   rbits = float r 的 32 位位型（8 个十六进制字符）⇒ 逐位精确、不经十进制往返
//   XHEX/YHEX = 原始字节的十六进制串（长度 = N*D*sizeof(dt)*2 / M*D*sizeof(dt)*2）
// 输出文件：一行一条用例 `tag E v0 v1 ... v{2E-1}`（E = M*K，行主序 int64）
#pragma once

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>

struct CaseRec {
    std::string tag;
    int64_t N = 0, M = 0, D = 0, K = 0, bx = 0, by = 0;
    int ign = 0, fp16 = 0;
    float r = 0.0f;
    std::vector<int64_t> px, py;
    std::vector<unsigned char> xb, yb;
    int64_t E() const { return M * K; }
    int64_t dtsz() const { return fp16 ? 2 : 4; }
};

static inline int hyp_hexdig(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static inline void hyp_hex2bytes(const std::string &s, std::vector<unsigned char> &v) {
    v.clear();
    v.reserve(s.size() / 2);
    for (size_t i = 0; i + 1 < s.size(); i += 2) {
        v.push_back((unsigned char)((hyp_hexdig(s[i]) << 4) | hyp_hexdig(s[i + 1])));
    }
}

static inline std::string hyp_bytes2hex(const std::vector<unsigned char> &v) {
    static const char *H = "0123456789abcdef";
    std::string s;
    s.resize(v.size() * 2);
    for (size_t i = 0; i < v.size(); ++i) {
        s[2 * i] = H[(v[i] >> 4) & 0xF];
        s[2 * i + 1] = H[v[i] & 0xF];
    }
    return s;
}

static inline bool hyp_read_cases(const char *path, std::vector<CaseRec> &out) {
    FILE *f = std::fopen(path, "rb");
    if (!f) { std::fprintf(stderr, "cannot open %s\n", path); return false; }
    std::string all;
    {
        char buf[1 << 16];
        size_t n;
        while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0) all.append(buf, n);
    }
    std::fclose(f);
    size_t i = 0;
    const size_t L = all.size();
    auto next = [&](std::string &tok) -> bool {
        while (i < L && (unsigned char)all[i] <= ' ') ++i;
        if (i >= L) return false;
        size_t b = i;
        while (i < L && (unsigned char)all[i] > ' ') ++i;
        tok.assign(all, b, i - b);
        return true;
    };
    auto i64 = [&](std::string *dummy) -> int64_t { (void)dummy; std::string t; next(t); return (int64_t)std::strtoll(t.c_str(), nullptr, 10); };
    while (i < L) {
        CaseRec c;
        std::string t;
        while (i < L && (unsigned char)all[i] <= ' ') ++i;
        if (i >= L) break;
        if (!next(c.tag)) break;
        c.N = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.M = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.D = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.K = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.ign = (int)std::strtol((next(t), t.c_str()), nullptr, 10);
        c.fp16 = (int)std::strtol((next(t), t.c_str()), nullptr, 10);
        {
            uint32_t bits = (uint32_t)std::strtoul((next(t), t.c_str()), nullptr, 16);
            std::memcpy(&c.r, &bits, 4);
        }
        c.bx = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.by = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.px.resize((size_t)(c.bx + 1));
        for (size_t q = 0; q < c.px.size(); ++q) c.px[q] = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        c.py.resize((size_t)(c.by + 1));
        for (size_t q = 0; q < c.py.size(); ++q) c.py[q] = (int64_t)std::strtoll((next(t), t.c_str()), nullptr, 10);
        hyp_hex2bytes((next(t), t), c.xb);
        hyp_hex2bytes((next(t), t), c.yb);
        out.push_back(std::move(c));
    }
    (void)i64;
    return true;
}
