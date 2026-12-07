"""DVPP crop wrapper for FERquick.

This module keeps the face-classification path on a YUV/NV12 dataflow:
full frame -> detector input -> DVPP crop/resize face ROI -> classifier input.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

import numpy as np

sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")


def align_up(value: int, alignment: int) -> int:
    return ((value + alignment - 1) // alignment) * alignment


def yuv420p_to_nv12(y_plane: np.ndarray, u_plane: np.ndarray, v_plane: np.ndarray) -> np.ndarray:
    height, width = y_plane.shape
    uv = np.empty((height // 2, width), dtype=np.uint8)
    uv[:, 0::2] = u_plane
    uv[:, 1::2] = v_plane
    return np.concatenate([y_plane.reshape(-1), uv.reshape(-1)])


def pad_nv12_for_dvpp(nv12: np.ndarray, width: int, height: int) -> tuple[np.ndarray, int, int]:
    stride_width = align_up(width, 16)
    stride_height = align_up(height, 2)
    if stride_width == width and stride_height == height:
        return nv12, stride_width, stride_height

    padded_y = np.full((stride_height, stride_width), 16, dtype=np.uint8)
    padded_uv = np.full((stride_height // 2, stride_width), 128, dtype=np.uint8)

    y_size = width * height
    src_y = nv12[:y_size].reshape(height, width)
    src_uv = nv12[y_size:].reshape(height // 2, width)
    padded_y[:height, :width] = src_y
    padded_uv[:height // 2, :width] = src_uv
    return np.concatenate([padded_y.reshape(-1), padded_uv.reshape(-1)]), stride_width, stride_height


@dataclass(frozen=True)
class FaceROI:
    x1: int
    y1: int
    x2: int
    y2: int

    @classmethod
    def from_bbox(cls, bbox: list[float], frame_width: int, frame_height: int, margin: float = 0.0) -> "FaceROI":
        x1, y1, x2, y2 = bbox
        width = max(2.0, x2 - x1)
        height = max(2.0, y2 - y1)

        # Use a square face crop so the classifier does not see stretched faces.
        side = max(width, height) * (1.0 + 2.0 * margin)
        cx = (x1 + x2) * 0.5
        cy = (y1 + y2) * 0.5

        x1 = cx - side * 0.5
        y1 = cy - side * 0.5
        x2 = cx + side * 0.5
        y2 = cy + side * 0.5

        if x1 < 0:
            x2 -= x1
            x1 = 0
        if y1 < 0:
            y2 -= y1
            y1 = 0
        if x2 > frame_width - 1:
            shift = x2 - (frame_width - 1)
            x1 = max(0.0, x1 - shift)
            x2 = frame_width - 1
        if y2 > frame_height - 1:
            shift = y2 - (frame_height - 1)
            y1 = max(0.0, y1 - shift)
            y2 = frame_height - 1

        x1 = max(0, int(np.floor(x1)))
        y1 = max(0, int(np.floor(y1)))
        x2 = min(frame_width - 1, int(np.ceil(x2)))
        y2 = min(frame_height - 1, int(np.ceil(y2)))

        # DVPP 4:2:0 ROI constraints:
        # left/top must be even, right/bottom must be odd.
        if x1 % 2 == 1:
            x1 -= 1
        if y1 % 2 == 1:
            y1 -= 1
        if x2 % 2 == 0:
            x2 = min(frame_width - 1, x2 + 1)
        if y2 % 2 == 0:
            y2 = min(frame_height - 1, y2 + 1)

        if x2 <= x1:
            x2 = min(frame_width - 1, x1 + 1)
            if x2 % 2 == 0:
                x2 = min(frame_width - 1, x2 + 1)
        if y2 <= y1:
            y2 = min(frame_height - 1, y1 + 1)
            if y2 % 2 == 0:
                y2 = min(frame_height - 1, y2 + 1)

        return cls(x1=x1, y1=y1, x2=x2, y2=y2)


class DvppFaceCropper:
    """Crop aligned face ROI from NV12 full frames using DVPP."""

    def __init__(self, acl_resource):
        import acl
        from acllite_image import AclLiteImage
        from acllite_imageproc import AclLiteImageProc
        import constants

        self._acl = acl
        self._AclLiteImage = AclLiteImage
        self._image_proc = AclLiteImageProc(acl_resource)
        self._constants = constants

    def destroy(self):
        if self._image_proc is not None:
            self._image_proc.destroy()
            self._image_proc = None

    def _destroy_roi_config(self, roi_config):
        if roi_config is not None and hasattr(self._acl.media, "dvpp_destroy_roi_config"):
            self._acl.media.dvpp_destroy_roi_config(roi_config)

    def crop_face(self, nv12: np.ndarray, frame_width: int, frame_height: int,
                  bbox: list[float], output_width: int, output_height: int) -> np.ndarray:
        roi = FaceROI.from_bbox(bbox, frame_width, frame_height)
        padded_nv12, stride_width, stride_height = pad_nv12_for_dvpp(nv12, frame_width, frame_height)
        src = self._AclLiteImage(
            padded_nv12,
            width=frame_width,
            height=frame_height,
            alignWidth=stride_width,
            alignHeight=stride_height,
        ).copy_to_dvpp()
        input_desc = None
        output_desc = None
        crop_config = None
        paste_config = None
        out_buffer = None
        out_image = None
        try:
            input_desc = self._image_proc._gen_input_pic_desc(src)
            out_stride_width = align_up(output_width, 16)
            out_stride_height = align_up(output_height, 2)
            out_buffer_size = out_stride_width * out_stride_height * 3 // 2
            out_buffer, ret = self._acl.media.dvpp_malloc(out_buffer_size)
            if ret != self._constants.ACL_SUCCESS:
                raise RuntimeError(f"dvpp_malloc failed: {ret}")

            output_desc = self._image_proc._gen_output_pic_desc(
                output_width,
                output_height,
                out_buffer,
                out_buffer_size,
            )

            crop_config = self._acl.media.dvpp_create_roi_config(roi.x1, roi.x2, roi.y1, roi.y2)
            paste_config = self._acl.media.dvpp_create_roi_config(
                0,
                output_width - 1,
                0,
                output_height - 1,
            )
            ret = self._acl.media.dvpp_vpc_crop_and_paste_async(
                self._image_proc._dvpp_channel_desc,
                input_desc,
                output_desc,
                crop_config,
                paste_config,
                self._image_proc._stream,
            )
            if ret != self._constants.ACL_SUCCESS:
                raise RuntimeError(f"dvpp_vpc_crop_and_paste_async failed: {ret}")

            ret = self._acl.rt.synchronize_stream(self._image_proc._stream)
            if ret != self._constants.ACL_SUCCESS:
                raise RuntimeError(f"acl.rt.synchronize_stream failed: {ret}")

            out_image = self._AclLiteImage(
                out_buffer,
                width=output_width,
                height=output_height,
                alignWidth=out_stride_width,
                alignHeight=out_stride_height,
                size=out_buffer_size,
                memory_type=self._constants.MEMORY_DVPP,
            )
            host = out_image.copy_to_host()
            data = host.byte_data_to_np_array()
            target_size = output_width * output_height * 3 // 2
            return data[:target_size].copy()
        finally:
            self._destroy_roi_config(crop_config)
            self._destroy_roi_config(paste_config)
            if input_desc is not None:
                self._acl.media.dvpp_destroy_pic_desc(input_desc)
            if output_desc is not None:
                self._acl.media.dvpp_destroy_pic_desc(output_desc)
            if out_image is None and out_buffer is not None:
                self._acl.media.dvpp_free(out_buffer)
