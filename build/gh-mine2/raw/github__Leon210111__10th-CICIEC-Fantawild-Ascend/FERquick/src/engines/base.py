"""Base ACL inference engine for FERquick."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")

import acl
import acllite.acllite_model as acl_model


class BaseACLEngine:
    """Minimal OM wrapper."""

    def __init__(self, model_path: str, device_id: int = 0):
        self.model_path = model_path
        self.device_id = device_id
        self.model = None
        self.input_shapes = []
        self.output_shapes = []
        self._model_desc = None

    def init(self):
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Model file not found: {self.model_path}")

        try:
            model = acl_model.AclLiteModel(self.model_path)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load OM model: {self.model_path}. "
                "The OM may be compiled for a different soc_version than the current device."
            ) from exc

        self.model = model
        self._model_desc = self.model._model_desc
        self.input_num = self.model._input_num
        self.output_num = self.model._output_size

        for index in range(self.input_num):
            dims = acl.mdl.get_input_dims(self._model_desc, index)
            self.input_shapes.append(tuple(dims[0]["dims"]) if dims else None)
        for index in range(self.output_num):
            dims = acl.mdl.get_output_dims(self._model_desc, index)
            self.output_shapes.append(tuple(dims[0]["dims"]) if dims else None)

        print(f"[INFO] Model loaded: {self.model_path}")
        print(f"[INFO] Inputs: {self.input_num}, Shapes: {self.input_shapes}")
        print(f"[INFO] Outputs: {self.output_num}, Shapes: {self.output_shapes}")

    def infer(self, input_data):
        if self.model is None:
            raise RuntimeError("Model not initialized")
        if not isinstance(input_data, list):
            input_data = [input_data]
        return self.model.execute(input_data)

    def release(self):
        if self.model is not None:
            self.model.destroy()
            self.model = None
            print("[INFO] Model resources released")
