        //   ===== [v2156 · 3/3-a] 本组 `gn`(<=16) 条查询的 `qix/qiy` **一次向量算完** =====
        //   原 v2153 在查询内层逐条 `Adds/Muls/Maxs/Mins` + 2 次夹取（≈4 条向量指令/查询，且全是标量发令），
        //   这里把窗口摊到组维：12 条向量指令服务 gn 条查询，查询内层退化成 2 次 UB 标量读。
        if (g2d) {
            const uint32_t ng8 = (uint32_t)(((gn + 7) & ~((int64_t)7)));
            Gather(gqfx, yi, gqou, 0u, ng8);
            PipeBarrier<PIPE_V>();
            Gather(gqfy, yi, gqou, 4u, ng8);
            PipeBarrier<PIPE_V>();
            Adds(gqfx, gqfx, -gBnX, ng8);
            PipeBarrier<PIPE_V>();
            Muls(gqfx, gqfx, gIvX, ng8);
            PipeBarrier<PIPE_V>();
            Maxs(gqfx, gqfx, 0.0f, ng8);
            PipeBarrier<PIPE_V>();
            Mins(gqfx, gqfx, (float)(gNX - 1), ng8);
            PipeBarrier<PIPE_V>();
            Adds(gqfy, gqfy, -gBnY, ng8);
            PipeBarrier<PIPE_V>();
            Muls(gqfy, gqfy, gIvY, ng8);
            PipeBarrier<PIPE_V>();
            Maxs(gqfy, gqfy, 0.0f, ng8);
            PipeBarrier<PIPE_V>();
            Mins(gqfy, gqfy, (float)(gNY - 1), ng8);
            PipeBarrier<PIPE_V>();
            Cast(gqix, gqfx, RoundMode::CAST_TRUNC, (int32_t)ng8);
            PipeBarrier<PIPE_V>();
            Cast(gqiy, gqfy, RoundMode::CAST_TRUNC, (int32_t)ng8);
            PipeBarrier<PIPE_ALL>();
        }
