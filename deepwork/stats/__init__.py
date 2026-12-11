"""Anki-style statistics window, split by section (v3.7). Importers use deepwork.stats as before."""
from .base import Stats
from .common import SECTIONS, SECTION_FN, SECTION_LABEL, parse_layout, format_layout

__all__ = ["Stats", "SECTIONS", "SECTION_FN", "SECTION_LABEL", "parse_layout", "format_layout"]
