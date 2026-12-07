"""Base ACL Inference Engine for Ascend NPU.

Equivalent to rtmlib's BaseTool but for Ascend ACL backend.
"""

import sys
import os
import numpy as np

# Add acllite path
ACLLITE_PATH = "/usr/local/Ascend/thirdpart/aarch64"
ACLLITE_LIB_PATH = "/usr/local/Ascend/thirdpart/aarch64/acllite"
sys.path.insert(0, ACLLITE_PATH)
sys.path.insert(0, ACLLITE_LIB_PATH)

import acllite.acllite_resource as acl_resource
import acllite.acllite_model as acl_model
import acllite.constants as const
import acl


class BaseACLEngine:
    """Base class for ACL model inference.

    This is the Ascend equivalent of rtmlib's BaseTool class.
    """

    def __init__(self, model_path, device_id=0):
        """
        Initialize ACL inference engine.

        Args:
            model_path: Path to .om model file
            device_id: Ascend device ID
        """
        self.model_path = model_path
        self.device_id = device_id
        self.model = None
        self.input_names = []
        self.output_names = []
        self.input_shapes = []
        self.output_shapes = []
        self._model_desc = None

    def init(self):
        """Initialize model and ACL resources."""
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Model file not found: {self.model_path}")

        # Create model instance (AclLiteModel auto-inits in __init__)
        self.model = acl_model.AclLiteModel(self.model_path)

        # Get model info
        self._model_desc = self.model._model_desc
        self.input_num = self.model._input_num
        self.output_num = self.model._output_size

        # Get input/output shapes
        for i in range(self.input_num):
            dims = acl.mdl.get_input_dims(self._model_desc, i)
            if dims:
                self.input_shapes.append(tuple(dims[0]["dims"]))
            else:
                self.input_shapes.append(None)

        for i in range(self.output_num):
            dims = acl.mdl.get_output_dims(self._model_desc, i)
            if dims:
                self.output_shapes.append(tuple(dims[0]["dims"]))
            else:
                self.output_shapes.append(None)

        print(f"[INFO] Model loaded: {self.model_path}")
        print(f"[INFO] Inputs: {self.input_num}, Shapes: {self.input_shapes}")
        print(f"[INFO] Outputs: {self.output_num}, Shapes: {self.output_shapes}")

    def infer(self, input_data):
        """
        Run inference on input data.

        Equivalent to rtmlib's inference() method.

        Args:
            input_data: Input tensor(s) as numpy array or list of arrays

        Returns:
            List of output tensors
        """
        if self.model is None:
            raise RuntimeError("Model not initialized. Call init() first.")

        # Ensure input is a list
        if not isinstance(input_data, list):
            input_data = [input_data]

        # Run inference
        outputs = self.model.execute(input_data)
        return outputs

    def get_input_shape(self, index=0):
        """Get input shape by index."""
        if index < len(self.input_shapes):
            return self.input_shapes[index]
        return None

    def get_output_shape(self, index=0):
        """Get output shape by index."""
        if index < len(self.output_shapes):
            return self.output_shapes[index]
        return None

    def release(self):
        """Release model resources."""
        if self.model is not None:
            self.model.destroy()
            self.model = None
            print("[INFO] Model resources released")
