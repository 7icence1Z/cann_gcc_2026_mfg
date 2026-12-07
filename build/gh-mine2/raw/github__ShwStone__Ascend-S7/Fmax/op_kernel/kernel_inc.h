#include "kernel_operator.h"
#include <type_traits>
using namespace AscendC;

constexpr uint64_t BUFFER_NUM(1);

#define DUMP(tensor)    DumpTensor(tensor, __LINE__, 64)
#define DUMPN(tensor, n) DumpTensor(tensor, __LINE__, n)
#define PRINTF(fmt, ...)                                                                           \
    printf("================LINE %d================\n" fmt, __LINE__, ##__VA_ARGS__);

#define SCAST         static_cast
#define SCAST_F16(x)  static_cast<float16_t>(static_cast<int16_t>(x))
#define VCAST(T, vec) vec.template ReinterpretCast<T>()
#define ALLOC(T, que) que.template AllocTensor<T>()
constexpr int MAX_SHAPE(4);
constexpr int DIM_LAST(MAX_SHAPE - 1);

#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))

using std::is_same_v;

template <class T, class... others>
inline constexpr bool is_one_of_v = (is_same_v<T, others> || ...);

template <class T>
inline constexpr bool is_valid_v = is_one_of_v<T, float, float16_t, int16_t, int32_t>;

template <class T> inline constexpr bool is_bit_8 = is_one_of_v<T, uint8_t, int8_t>;

template <class T> inline constexpr bool is_bit_64 = is_same_v<T, int64_t>;

template <class T> struct reduce {
    using type = T;
};
template <> struct reduce<bool> {
    using type = uint8_t;
};
template <> struct reduce<bfloat16_t> {
    using type = float16_t;
};
template <class T> using reduce_t = typename reduce<T>::type;

template <class T> struct block {
    constexpr static int64_t value = 32 / sizeof(T);
};
template <class T> constexpr static int64_t block_n = block<T>::value;
