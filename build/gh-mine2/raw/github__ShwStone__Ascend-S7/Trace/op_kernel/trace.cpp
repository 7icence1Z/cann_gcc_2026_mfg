#include "kernel_inc.h"

template <class T> class KernelTrace {
  public:
    __aicore__ inline KernelTrace() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, int count, int step, int tile_length) {
        this->count = count;
        this->step  = step;
        this->tile  = tile_length;

        loop_count = count / tile;
        last_tile  = count - tile * loop_count;
        if (last_tile == 0) last_tile = tile;
        else loop_count++;

        PRINTF("count:      %d\n"
               "step:       %d\n"
               "tile:       %d\n"
               "loop_count: %d\n"
               "last_tile:  %d\n",
               count, step, tile, loop_count, last_tile);

        input_global.SetGlobalBuffer((__gm__ copy_type_t<T> *)x, count * step);
        output_global.SetGlobalBuffer((__gm__ res_type_t<T> *)y, 1);

        pipe.InitBuffer(input_que, BUFFER_NUM, 32 * tile);
        if constexpr (is_same_v<T, int64_t>) pipe.InitBuffer(index_buf, 8 * tile);
        else pipe.InitBuffer(index_buf, 4 * tile);
    }
    __aicore__ inline void Process() {
        res   = 0;
        index = index_buf.Get<uint32_t>();

        int  max_len      = (loop_count == 1 ? last_tile : tile);
        auto signed_index = VCAST(int, index);
        
        // assert(tile <= 2048)
        // cannot use CreateVecIndex

        if constexpr (is_same_v<T, int64_t>) {
            for (int i = 0; i < 8; i += 2) {
                signed_index(i)     = i * 16;
                signed_index(i + 1) = i * 16 + 4;
            }
            for (int len = 8; len < 4096; len <<= 1) {
                Adds(signed_index[len], signed_index, len * 16, len);
            }
        } else {
            for (int i = 0; i < 8; i++) signed_index(i) = i * 32;
            for (int len = 8; len < 2048; len <<= 1) {
                Adds(signed_index[len], signed_index, len * 32, len);
            }
        }
        for (int i = 0; i < loop_count; i++) {
            CopyIn(i);
            Compute(i);
        }
        output_global(0) = res;
    }

  private:
    __aicore__ inline void CopyIn(int id) {
        int  cur_len     = ((id == loop_count - 1) ? last_tile : tile);
        auto input_local = ALLOC(copy_type_t<T>, input_que);

        DataCopyExtParams copyParams{SCAST<uint16_t>(cur_len), SCAST<uint16_t>(sizeof(T)),
                                     SCAST<uint32_t>(sizeof(T) * (step - 1)), 0, 0};
        DataCopyPadExtParams<copy_type_t<T>> padParams{
            true, 0, block_n<copy_type_t<T>> - (sizeof(T) / sizeof(copy_type_t<T>)), 0};

        DataCopyPad(input_local, input_global[id * tile * step], copyParams, padParams);
        input_que.EnQue(input_local);
    }
    __aicore__ inline void Compute(int id) {
        int  cur_len     = ((id == loop_count - 1) ? last_tile : tile);
        auto input_local = input_que.DeQue<T>();

        if constexpr (is_same_v<T, float>) {
            Gather(input_local, input_local, index, 0, cur_len);
            ReduceSum(input_local, input_local, input_local, cur_len);
            res += SCAST<T>(input_local(0));
        } else {
            auto input_float = VCAST(float, input_local);
            if constexpr (is_same_v<T, int64_t>)
                Gather(input_float, input_float, index, 0, cur_len * 2);
            else Gather(input_local, input_local, index, 0, cur_len);

            if constexpr (sizeof(T) == 1) {
                auto input_half = VCAST(float16_t, input_local);
                Cast(input_half[tile], input_local, RoundMode::CAST_NONE, cur_len);
                Cast(input_float[tile * 2], input_half[tile], RoundMode::CAST_NONE, cur_len);
            } else Cast(input_float[tile * 2], input_local, cast_mode<T>, cur_len);

            ReduceSum(input_float[tile * 2], input_float[tile * 2], input_float[tile * 2], cur_len);
            res += SCAST<res_type_t<T>>(SCAST<float>(input_float(tile * 2)));
        }

        input_que.FreeTensor(input_local);
    }

    TPipe                        pipe;
    GlobalTensor<copy_type_t<T>> input_global;
    GlobalTensor<res_type_t<T>>  output_global;
    TQue<TPosition::VECIN, 1>    input_que;
    TBuf<TPosition::VECCALC>     index_buf;
    LocalTensor<uint32_t>        index;

    int           count, step, tile;
    int           last_tile, loop_count;
    res_type_t<T> res;
};

extern "C" __global__ __aicore__ void trace(GM_ADDR x, GM_ADDR y, GM_ADDR workspace,
                                            GM_ADDR tiling) {
    GET_TILING_DATA(tiling_data, tiling);
    KernelTrace<DTYPE_X> op;

    op.Init(x, y, tiling_data.count, tiling_data.step, tiling_data.tile_length);
    op.Process();
}
