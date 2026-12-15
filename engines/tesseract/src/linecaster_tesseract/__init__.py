"""Tesseract engines for linecaster (tesserocr, Tesseract 5.5): its LSTM recognizer on the lines a line step found,
and Tesseract on the whole page with its own page segmentation."""
from linecaster_tesseract.page import TesseractPageEngine
from linecaster_tesseract.recognizer import TesseractRecognitionEngine

__all__ = ["TesseractPageEngine", "TesseractRecognitionEngine"]
