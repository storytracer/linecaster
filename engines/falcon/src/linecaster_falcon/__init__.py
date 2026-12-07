"""Falcon OCR engines for linecaster: TII's ``falcon-perception`` inference engine (PyTorch, its paged engine with
continuous batching) on whole pages."""
from linecaster_falcon.recognizer import FalconPagedEngine

__all__ = ["FalconPagedEngine"]
