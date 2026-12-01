# v1999-us4-bd20-batch

- Base: `ops/radius/v1998-us4-bd12-batch` with `op_host/radius.cpp` restored to `v1996-all8-d2gmask` (`cap = 20`).
- Isolates pure `Tb=4` batched distance + batch CompareScalar + whole-core wide magic chain in `RadiusSmallDirect` at `blockDim=20` (1 single batch covers all 4 queries/core on c1/c7!).
- Also retains v1996 c6=261.9us (Tb=4 512-tier) and c3=73.0us (D=2 GatherMask).
- sid = 未发
