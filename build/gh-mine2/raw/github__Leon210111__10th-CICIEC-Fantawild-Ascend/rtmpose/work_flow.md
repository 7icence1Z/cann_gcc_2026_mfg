local:
read image(rgb) -> yolo preprocess (unifrom + change size from （h w c）to (1, c, h, w), padding) -> no_aipp infer
-> yolo postprocess(nms, bbox) -> rtmpose preprocess(bbox affine resize + HWC -> NCHW) -> no aipp rtmpose infer ->
rtmpose postprocess(simcc_x + simcc_y) + draw_skeleton

live:
read livestreaeam(h264) -> preprocess in poseruntime process_yuv420p_frame(h264->yuv->bgr)-> preprocess (change size from （h w c）to (1, c, h, w)) -> no_aipp infer  -> yolo postprocess(nms, bbox) -> rtmpose preprocess(bbox affine resize + HWC -> NCHW) -> no aipp rtmpose infer ->
rtmpose postprocess(simcc_x + simcc_y) + draw_skeleton