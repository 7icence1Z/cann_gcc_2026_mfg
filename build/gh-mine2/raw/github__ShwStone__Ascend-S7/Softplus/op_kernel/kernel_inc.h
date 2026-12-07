#include "kernel_operator.h"
using namespace AscendC;
using std::is_same_v;

constexpr int MANUAL_BUFFER_NUM(2);

#define DUMP(tensor)     DumpTensor(tensor, __LINE__, 16)
#define DUMPN(tensor, n) DumpTensor(tensor, __LINE__, n)
#define PRINTF(fmt, ...)                                                                           \
    printf("================LINE %d================\n" fmt, __LINE__, ##__VA_ARGS__);

#define SCAST         static_cast
#define VCAST(T, vec) vec.template ReinterpretCast<T>()
#define ALLOC(T, que) que.template AllocTensor<T>()

template <class T> constexpr static int64_t block_n  = 32 / sizeof(T);
template <class T> constexpr static int64_t cast_n   = 4 / sizeof(T);
template <class T> constexpr static int64_t repeat_n = 256 / sizeof(T);

template <class T> __aicore__ inline float cast_fp32(T x) { return SCAST<float>(x); }
template <> __aicore__ inline float        cast_fp32(bfloat16_t x) { return ToFloat(x); }

template <class T> struct fastdiv;
template <> struct fastdiv<float> {
    using type                 = int32_t;
    constexpr static int expid = 23;
};
template <> struct fastdiv<float16_t> {
    using type                 = int16_t;
    constexpr static int expid = 10;
};
template <class T> using fastdiv_t            = typename fastdiv<T>::type;
template <class T> constexpr static int expid = fastdiv<T>::expid;

template <class T> __aicore__ inline int check_fastdiv(float p) {
    if (p == 1.0f) return 0;
    else if (p == 0.500f) return (1 << expid<T>);
    else if (p == 2.000f) return -(1 << expid<T>);
    // else if (p == 0.250f) return (2 << expid<T>);
    // else if (p == 0.125f) return (3 << expid<T>);
    else return -1;
}

template <class T> struct calc_type_helper {
    using type = T;
};
template <> struct calc_type_helper<bfloat16_t> {
    using type = float;
};
template <class T> using calc_t = typename calc_type_helper<T>::type;

template <class T> constexpr static bool is_casting = (is_same_v<T, bfloat16_t>);