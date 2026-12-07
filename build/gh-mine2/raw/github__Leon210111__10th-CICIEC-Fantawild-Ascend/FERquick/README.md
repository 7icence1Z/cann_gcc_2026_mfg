#local stream:
cv2.read() BGR flow -> fer_runtime process_bgr_frame YUV420P -> fer_runtime process_yuv420p_frame 
1.-> detect preprocess_bgr bgr -> face_detector retinface.om (no aipp)
2.-> yuv420 -> nv12(DVPP only accepted) -> emotion_classifier  classify_nv12 (aipp will do NV122RGB)


#live stream:
camera h264 -> webrtc_server _extract_video_codecs judge the video format(h264) -> 
_consume_track yuv -> fer_runtime process_yuv420p_frame 
1.-> detect preprocess_bgr bgr -> face_detector retinface.om (no aipp)
2.-> yuv420 -> nv12(DVPP only accepted) -> emotion_classifier  classify_nv12 (aipp will do NV122RGB)