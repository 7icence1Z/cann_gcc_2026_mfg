# v159-windowprobe

纯计数器窗口探针：不读 x，只填 min(xe-xb,K) 个槽 ⇒ precision = z_w/2 + 3/160，z_w = 2p - 0.0375 就是平均窗口宽度/K。
