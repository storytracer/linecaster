# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     # what a pipeline runs in: Ray for --on ray and the ray commands (a Job leaves it out); nvImageCodec to decode
#     # and encode page images on NVIDIA GPUs, used where the machine has one (its wheels install anywhere); RapidFuzz
#     # for the scorer's edit counts; docling-core, with which the chat adapters of the Docling models read their
#     # answers (DocLang, DocTags) in the pipeline's process
#     "linecaster[ray,nvimgcodec,rapidfuzz,docling]",
#     # the MediaWiki importer (wikitextprocessor, pinned to a commit): importers run in the pipeline's process
#     "linecaster-mediawiki",
# ]
#
# [tool.uv.sources]
# linecaster = { path = "..", editable = true }
# linecaster-mediawiki = { path = "../engines/mediawiki", editable = true }
# ///
"""The environment pipelines run in: the ``linecaster`` command with Ray and no model engine. ``linecaster
transcribe``, ``harvest``, ``convert``, ``bind``, ``import`` and ``score`` start here (``uv run --script
environments/linecaster-pipeline.py <verb> ...``), and so do a Ray cluster's workers; the engines run in their own
packages' environments, behind servers each task starts."""
from linecaster.cli import main

if __name__ == "__main__":
    main()
