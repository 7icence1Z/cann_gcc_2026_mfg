"""ctypes wrapper for C++ preprocess.so"""
import ctypes
import numpy as np
import os

_lib = ctypes.CDLL(os.path.join(os.path.dirname(__file__), 'preprocess.so'))

_lib.top_down_affine_batch.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.c_int,
    ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
]
_lib.top_down_affine_batch.restype = None

_lib.normalize_nchw_batch.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
]
_lib.normalize_nchw_batch.restype = None


class PreprocessBuffer:
    """Pre-allocated buffers to avoid per-call malloc."""

    def __init__(self, max_batch: int, out_w: int, out_h: int, mean, std):
        self.max_batch = max_batch
        self.out_w = out_w
        self.out_h = out_h
        self.mean = np.array(mean, dtype=np.float32)
        self.std  = np.array(std,  dtype=np.float32)
        self._imgs    = np.empty((max_batch, out_h, out_w, 3), dtype=np.uint8)
        self._centers = np.empty((max_batch, 2), dtype=np.float32)
        self._scales  = np.empty((max_batch, 2), dtype=np.float32)
        self._tensor  = np.empty((max_batch, 3, out_h, out_w), dtype=np.float32)

    def __call__(self, img: np.ndarray, bboxes):
        n = len(bboxes)
        bboxes_arr = np.asarray(bboxes, dtype=np.float32)

        _lib.top_down_affine_batch(
            img.ctypes.data_as(ctypes.c_void_p),
            img.shape[0], img.shape[1],
            bboxes_arr.ctypes.data_as(ctypes.c_void_p), n,
            self.out_w, self.out_h,
            self._imgs.ctypes.data_as(ctypes.c_void_p),
            self._centers.ctypes.data_as(ctypes.c_void_p),
            self._scales.ctypes.data_as(ctypes.c_void_p),
        )
        _lib.normalize_nchw_batch(
            self._imgs.ctypes.data_as(ctypes.c_void_p),
            n, self.out_h, self.out_w,
            self.mean.ctypes.data_as(ctypes.c_void_p),
            self.std.ctypes.data_as(ctypes.c_void_p),
            self._tensor.ctypes.data_as(ctypes.c_void_p),
        )
        return self._tensor[:n], self._centers[:n], self._scales[:n]


def preprocess_batch(img, bboxes, out_w, out_h, mean, std):
    """Stateless version (allocates each call). Use PreprocessBuffer for speed."""
    n = len(bboxes)
    buf = PreprocessBuffer(n, out_w, out_h, mean, std)
    return buf(img, bboxes)

