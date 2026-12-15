"""kraken's own baseline segmenter, unchanged: ``SegmentationTaskModel`` on kraken's default segmentation model
(BLLA), as ``kraken segment -bl`` runs it.

The model finds the page's lines (a baseline and a boundary polygon each) and its regions, and kraken puts the lines
in its reading order. ``SegmentationInferenceConfig`` keeps its defaults: nothing is set but the text direction and
where the model runs.
"""
from __future__ import annotations

import logging

import numpy as np
from PIL import Image

#: the catalog's model document of kraken's default segmentation model
MODEL_ID = "kraken-blla"


class KrakenSegmenter:
    """``kraken.tasks.SegmentationTaskModel`` with a ``SegmentationInferenceConfig`` of kraken's defaults."""

    def __init__(self, model_path, device: str = "auto", text_direction: str = "horizontal-lr"):
        import torch

        from kraken.configs import SegmentationInferenceConfig
        from kraken.tasks import SegmentationTaskModel

        logging.getLogger("lightning.pytorch.utilities.rank_zero").setLevel(logging.WARNING)
        torch.backends.cudnn.benchmark = False   # no autotuning: the same kernels for the same shapes every run
        self.task = SegmentationTaskModel.load_model(str(model_path))
        self.config = SegmentationInferenceConfig(text_direction=text_direction,
                                                  accelerator="cpu" if device == "cpu" else "auto")

    def segment(self, image):
        """kraken's ``Segmentation`` of the page image (a PIL image or an RGB array)."""
        im = image if isinstance(image, Image.Image) else Image.fromarray(np.asarray(image, dtype=np.uint8))
        return self.task.predict(im=im, config=self.config)
