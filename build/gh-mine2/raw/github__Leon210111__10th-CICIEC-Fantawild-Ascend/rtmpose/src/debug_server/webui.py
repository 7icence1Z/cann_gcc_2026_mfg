"""Gradio WebUI for RTMPose Ascend Engine.

A simple web interface for testing pose estimation with the new engine structure.
Based on rtmlib webui.py but adapted for Ascend NPU.
"""

import gradio as gr
import numpy as np
import cv2

from src.engines import body
from src.visualization import draw_skeleton

cached_model = {}


def predict(img,
            openpose_skeleton,
            model_type,
            black_bg=False,
            backend='ascend',
            device='npu'):
    """Run pose estimation on uploaded image.

    Args:
        img: Input image (numpy array)
        openpose_skeleton: Whether to use OpenPose skeleton format
        model_type: 'body' or 'wholebody' (only body supported now)
        black_bg: Whether to draw on black background
        backend: Backend type (always 'ascend')
        device: Device type (always 'npu')

    Returns:
        Output image with skeleton drawn
    """

    if model_type != 'body':
        return img  # Only body supported for now

    # Model paths (update these to your actual model paths)
    det_model = 'models/om_aipp/yolox_m_640x640_aipp.om'
    pose_model = 'models/om_aipp/rtmpose_m_256x192_aipp.om'

    model_id = str((model_type, openpose_skeleton, black_bg, backend, device))

    if model_id in cached_model:
        model = cached_model[model_id]
    else:
        try:
            model = Body(
                det=det_model,
                det_input_size=(640, 640),
                pose=pose_model,
                pose_input_size=(256, 192),
                to_openpose=openpose_skeleton,
                backend=backend,
                device=device
            )
            cached_model[model_id] = model
        except Exception as e:
            print(f"Error loading model: {e}")
            return img

    try:
        keypoints, scores = model(img)

        if black_bg:
            img_show = np.zeros_like(img, dtype=np.uint8)
        else:
            img_show = img.copy()

        img_show = draw_skeleton(img_show,
                                 keypoints,
                                 scores,
                                 openpose_skeleton=openpose_skeleton,
                                 kpt_thr=0.4)

        return img_show[:, :, ::-1]  # BGR to RGB for Gradio

    except Exception as e:
        print(f"Error during inference: {e}")
        return img


with gr.Blocks(title="RTMPose Ascend Engine") as demo:

    gr.Markdown("# RTMPose Ascend Engine WebUI")
    gr.Markdown("Upload an image to test pose estimation with Ascend NPU acceleration.")

    with gr.Tab('Upload-Image'):
        with gr.Row():
            with gr.Column():
                input_img = gr.Image(type='numpy', label='Input Image')

                openpose_skeleton = gr.Checkbox(
                    label='OpenPose Skeleton',
                    info='Draw OpenPose-style skeleton (18 keypoints)',
                    value=False
                )

                black_bg = gr.Checkbox(
                    label='Black Background',
                    info='Draw skeleton on black background',
                    value=False
                )

                model_type = gr.Dropdown(
                    ['body'],  # Only body supported now
                    label='Keypoint Type',
                    info='Body keypoints (17 COCO / 18 OpenPose)',
                    value='body'
                )

                button = gr.Button('Run Inference', variant='primary')

            with gr.Column():
                out_image = gr.Image(type='numpy', label='Output')

                gr.Markdown("""
                ### Model Info
                - **Detection**: YOLOX-M (640x640)
                - **Pose**: RTMPose-M (256x192)
                - **Backend**: Ascend NPU with AIPP
                - **Input**: NV12 format (zero-copy)
                """)

        gr.Examples(
            examples=[
                ['assets/test.jpg', False, False],
                ['assets/test.jpg', True, False],
                ['assets/test.jpg', False, True],
            ],
            inputs=[input_img, openpose_skeleton, black_bg],
            label='Example Images'
        )

        button.click(
            predict,
            inputs=[input_img, openpose_skeleton, model_type, black_bg],
            outputs=out_image
        )

if __name__ == '__main__':
    gr.close_all()
    demo.queue()
    demo.launch(
        server_name='0.0.0.0',
        server_port=7860,
        share=False
    )
