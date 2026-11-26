# v778-probe-dup64

- 血统：`v776-pairgrid`（`4D4AF140D1D7394F749EC0CB1A14B70B`）。
- 唯一变量：burst 臂空槽铺底**之前**插入单条 API 探针 `dup64`（随后真铺底整段覆盖 ⇒ 语义逐字节不变）。
- 判：`RUN rc=0` ⇒ 该 API 真机可用；`507015 / vec error` ⇒ 不可用。
- md5 `8104C82BB9BFD3A9C9458C417D3DAF90`，164677 B（+187）。
