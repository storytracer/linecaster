"""The engine API: what an engine package may import from linecaster besides the data model (``linecaster.data``).

An engine package (``linecaster-kraken``, ``linecaster-paddlex``, ``linecaster-tesseract``, a downstream project's own)
depends on these names and on ``linecaster.data`` only, so linecaster's internals can change without breaking it
(``tests/test_import_rule.py`` reads the engine packages in ``engines/`` and fails on any other ``linecaster``
import):

* ``Engine``: the protocol of a model engine (``engine_id``, ``step``, ``capabilities``, ``Options``, ``load()``,
  ``__call__(image, transcription, **params) -> Transcription``); ``Capabilities``, the model of ``capabilities``
  (unit and produces), from the catalog's schema. Two optional attributes: ``image_input`` (``"bytes"``: the engine
  takes the image file's bytes, not an RGB array) and ``max_in_flight`` (more than 1: the engine batches the pages
  in flight itself, and ``linecaster serve`` calls it from that many threads, one page per call);
* the weight helpers: ``weights_of`` (a model pin as the ``weights`` a preset passes), ``hf_file`` and
  ``hf_snapshot`` (a Hugging Face pin's files, checked against their pinned sha256), and ``model_entry`` (a model's
  catalog entry, for lookups);
* ``drop_damaged_png_chunks``: an image file's bytes without a PNG's ancillary chunks whose checksum is wrong, which
  Pillow refuses and libpng skips (``linecaster.images.drop_damaged_png_chunks``), for an engine that hands the bytes
  to its package;
* for an engine whose model answers with blocks or with its own markup (``linecaster.engines.blocks``): ``Block``
  and ``add_blocks`` (labelled blocks with boxes as regions and their lines), ``html_lines`` (a block of HTML as
  lines of text), ``picture_placeholders`` (picture placeholders in a page's Markdown as picture regions) and
  ``place_blocks`` (boxes on a model's grid put on the page image);
* ``from_hocr``: an hOCR file read into a transcription (``linecaster.formats.from_hocr``), for an engine whose
  library answers with hOCR;
* for importers (step ``import``): ``Importer``, the base of the import engines; ``conventions`` (a conventions
  entry of the catalog, resolved: ``ResolvedConventions``); ``HtmlConverter`` (HTML into a transcription under
  conventions); ``SourceMap`` (anchors into a source text by alignment); ``ConventionsDoc`` and
  ``resolve_conventions`` (an entry and its chain resolved without the catalog, for tests); ``SourceFile`` is in
  the data model.

Import-light, like the data model: the catalog is imported only when a helper is called.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Protocol, runtime_checkable

from linecaster.data.transcription import Transcription

from linecaster.formats.html import HtmlConverter, HtmlReading
from linecaster.formats.hocr import from_hocr
from linecaster.conventions.anchors import SourceMap
from linecaster.conventions.model import ConventionsDoc
from linecaster.conventions.resolve import ResolvedConventions, resolve as resolve_conventions
from linecaster.engines.blocks import Block, add_blocks, html_lines, picture_placeholders, place as place_blocks
from linecaster.engines.importers import Importer

if TYPE_CHECKING:
    from linecaster.catalog.schema import Capabilities, ModelDoc

__all__ = ["add_blocks", "Block", "from_hocr", "html_lines", "picture_placeholders", "place_blocks", "Capabilities", "conventions",
           "drop_damaged_png_chunks", "Engine", "hf_file", "hf_snapshot",
           "ConventionsDoc", "HtmlConverter", "HtmlReading", "Importer", "model_entry", "ResolvedConventions",
           "resolve_conventions", "SourceMap", "weights_of"]


def drop_damaged_png_chunks(data: bytes) -> bytes:
    """``data`` without a PNG's ancillary chunks whose checksum is wrong; anything else unchanged
    (``linecaster.images.drop_damaged_png_chunks``, imported on the call).

    Args:
        data: the image file's bytes.
    """
    from linecaster.images.convert import drop_damaged_png_chunks as drop

    return drop(data)


@runtime_checkable
class Engine(Protocol):
    """The protocol of a model engine: a class with a versioned id that implements one catalog step.

    ``engine_id`` is ``<provider>.<step>[.<variant>].v<n>`` (the entry point's name in the group
    ``linecaster.engines``), ``step`` one of the catalog's steps, ``capabilities`` ``{"unit": ..., "produces":
    [...]}`` in the parts vocabulary, ``Options`` a pydantic model of its keyword arguments, each field with a
    description (a preset's ``weights`` besides). ``load()`` loads the weights (exactly the pin it was given);
    ``__call__`` takes the page image as an RGB array (``None`` when the step needs no pixels for the page; the
    image file's bytes, as the reader brought them, for an engine whose optional ``image_input`` is ``"bytes"``: a
    vendor's package that decodes the file itself) and the transcription so far, and returns the transcription with
    one ``Annotator`` appended (``Transcription.add_annotator``, first) and its annotations added, each naming that
    annotator; it changes nothing that was there (only a line's ``region`` or ``reading`` may be set where it was
    ``None``). A page engine may return a new ``Transcription`` with its own annotator instead.
    ``linecaster.testing.check_engine`` checks an engine class against it.
    """

    engine_id: ClassVar[str]
    step: ClassVar[str]
    capabilities: ClassVar[dict]

    def load(self) -> None: ...

    def __call__(self, image: Any, transcription: Transcription, **params: Any) -> Transcription: ...


def __getattr__(name: str):
    if name == "Capabilities":          # from the catalog's schema, imported when asked for (import-light)
        from linecaster.catalog.schema import Capabilities

        return Capabilities
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def weights_of(model_id: str, revision: str | None = None) -> dict:
    """Returns the ``weights`` of a model pin, as a preset passes them to its engine.

    ``{"model", "source", "revision", "files"}``: the catalog model's id and source, the pin's revision and its
    files with their sha256.

    Args:
        model_id: the catalog model, e.g. ``kraken-ppocrv6-medium``; unknown is a ``CatalogError``.
        revision: the pin; ``None``: the model's newest pin.
    """
    from linecaster.catalog.fetch import weights_of as fetch

    return fetch(model_id, revision)


def hf_file(weights: dict, name: str, download: bool = True) -> Path:
    """Returns one pinned file of a Hugging Face pin, from the Hugging Face cache or downloaded, checked.

    A file whose sha256 differs from the pin is a ``CatalogError``; so is a pin that is not on Hugging Face.

    Args:
        weights: the pin (``weights_of``, or what a preset passes).
        name: the file's path in the repository, one of the pin's files.
        download: ``False``: only the cache (``HF_HUB_OFFLINE``-like); a missing file raises.
    """
    from linecaster.catalog.fetch import hf_file as fetch

    return fetch(weights, name, download)


def hf_snapshot(weights: dict, download: bool = True) -> Path:
    """Returns a whole Hugging Face pin as a folder, from the cache or downloaded, every pinned file checked.

    Args:
        weights: the pin (``weights_of``, or what a preset passes).
        download: ``False``: only the cache; a missing file raises.
    """
    from linecaster.catalog.fetch import hf_snapshot as fetch

    return fetch(weights, download)


def conventions(ref: str) -> "ResolvedConventions":
    """A conventions entry of the catalog with its chain resolved (by its ``id``), for an importer that applies a source's conventions.

    Args:
        ref: the entry, e.g. ``example@1``.
    """
    from linecaster.catalog.registry import catalog

    return catalog().conventions(ref)


def model_entry(model_id: str) -> "ModelDoc | None":
    """Returns a model's catalog entry (its source, pins, license), or ``None`` when the catalog has none.

    Args:
        model_id: the catalog model's id, e.g. ``pp-ocrv6-medium-det-onnx``.
    """
    from linecaster.catalog.registry import catalog

    entry = catalog().models.get(model_id)
    return entry[1] if entry is not None else None
