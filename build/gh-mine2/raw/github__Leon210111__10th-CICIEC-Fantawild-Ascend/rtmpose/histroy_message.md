#project iterate history:
local image no aipp infer:
    body(17 keys) + det + pose mode:
    inital:
        det:
        1.use /home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_m_640x640.om(fp16)
        pose:
        2.use /home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_m_640x640.om(fp16)
        Det preprocess:  8.6 ms
        Det inference:   82.5 ms
        Det postprocess: 0.4 ms
        Pose preprocess: 5.0 ms x2
        Pose inference:  8.7 ms x2
        Pose postprocess:0.4 ms x2
        Total: 119.6 ms (8.4 FPS)
        Detected 2 person(s)
        Keypoints shape: (2, 17, 2)
        Scores shape: (2, 17)
        Score stats: min=0.213 max=1.051 mean=0.693
    
    current:
        det:
        1.use /home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/yolox_tiny_416_416.om(fp16)
        pose:
        2.use /home/HwHiAiUser/nvme/ai_development/rtmpose/models/om/rtmpose_s_256x192_fp32.om(fp32, fp16 is too weak)
        Det preprocess:  4.4 ms
        Det inference:   26.4 ms
        Det postprocess: 0.4 ms
        Pose preprocess: 5.0 ms x2
        Pose inference:  6.7 ms x2
        Pose postprocess:0.4 ms x2
        Total: 55.3 ms (18.1 FPS)
        Detected 2 person(s)
        Keypoints shape: (2, 17, 2)
        Scores shape: (2, 17)
        Score stats: min=0.174 max=1.175 mean=0.782
    
    advance:
       use dvpp to pad and resize(replace top_down_affine)
       use c++ ops to do postorocess

live camera aipp infer:



