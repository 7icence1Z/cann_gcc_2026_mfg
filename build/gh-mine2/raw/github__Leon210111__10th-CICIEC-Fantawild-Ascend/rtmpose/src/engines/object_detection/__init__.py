"""Object detection engines for Ascend NPU."""

from .yolox import YOLOX
from .rtmdet import RTMDet
from .post_processings import multiclass_nms

__all__ = ['YOLOX', 'multiclass_nms','RTMDet']
