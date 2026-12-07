"""FER runtime package."""

from .context import LetterboxParams, RuntimeState

__all__ = ["LetterboxParams", "RuntimeState", "FERPipelineRuntime"]


def __getattr__(name):
    if name == "FERPipelineRuntime":
        from .fer_runtime import FERPipelineRuntime
        return FERPipelineRuntime
    raise AttributeError(name)
