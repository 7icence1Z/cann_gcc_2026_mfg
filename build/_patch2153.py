import io
p='build/v2153_verify.py'
s=io.open(p,encoding='utf-8').read()
s=s.replace("    m = 16 * BN                                        # 每核 16 条查询（= GRP，最紧的一档）\n    qy = (rng.random((m, 2))).astype(np.float32)",
            "    Q = 40                                             # 对拍用查询数（逐查询独立，够覆盖边界）\n    qy = (rng.random((Q, 2))).astype(np.float32)")
s=s.replace("qy[0] = np.float32(-5.0)                           # 越界查询（左侧）\n    qy[1] = np.float32(9.0)                            # 越界查询（右侧，成对填充）",
            "qy[0] = np.float32(-5.0)                           # 越界查询（左下）\n    qy[1] = np.float32(9.0)                            # 越界查询（右上）\n    qy[2] = np.float32(0.5)                            # 贴中心\n    qy[3] = np.float32(1.0)                            # 贴 bbox 角（cell 钳位边界）")
s=s.replace("o, ok, info = grid2d(x, y, qy, kk, r, r2, m // BN, nu)",
            "o, ok, info = grid2d(x, y, qy, kk, r, r2, NQ_PER_CORE, nu)")
s=s.replace("BN = 40", "BN = 40\nNQ_PER_CORE = 300   # c6 判题机 m/bn 的估计值（m~12000 / bn=40）；摊销门用它")
io.open(p,'w',encoding='utf-8',newline='\n').write(s)
print('patched2')
