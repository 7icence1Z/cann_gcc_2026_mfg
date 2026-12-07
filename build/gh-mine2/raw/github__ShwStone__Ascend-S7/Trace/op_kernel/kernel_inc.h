#include "kernel_operator.h"
using namespace AscendC;
using std::is_same_v;

constexpr uint64_t BUFFER_NUM(2);

#define DUMP(tensor)     DumpTensor((tensor), __LINE__, 64)
#define DUMPN(tensor, n) DumpTensor((tensor), __LINE__, (n))
#define PRINTF(fmt, ...)                                                                           \
    printf("================LINE %d================\n" fmt, __LINE__, ##__VA_ARGS__);

#define SCAST         static_cast
#define VCAST(T, vec) vec.template ReinterpretCast<T>()
#define ALLOC(T, que) que.template AllocTensor<T>()

template <class T> struct res_type {
    using type = int64_t;
};

template <> struct res_type<float> {
    using type = float;
};

template <class T> using res_type_t = typename res_type<T>::type;

template <class T> struct copy_type {
    using type = T;
};

template <> struct copy_type<int64_t> {
    using type = int;
};

template <class T> using copy_type_t = typename copy_type<T>::type;

template <class T> constexpr static int64_t block_n  = 32 / sizeof(T);
template <class T> constexpr static int64_t repeat_n = 256 / sizeof(T);

template <class T> constexpr static auto cast_mode          = RoundMode::CAST_NONE;
template <> constexpr static auto        cast_mode<int64_t> = RoundMode::CAST_RINT;
template <> constexpr static auto        cast_mode<int32_t> = RoundMode::CAST_RINT;
