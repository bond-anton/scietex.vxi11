"""Sphinx configuration for scietex.vxi11."""

import os
import sys

sys.path.insert(0, os.path.abspath("../src"))

from scietex.vxi11 import __version__  # noqa: E402

project = "scietex.vxi11"
author = "Anton Bondarenko"
copyright = "2025, Anton Bondarenko"
release = __version__
version = __version__

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
]

source_suffix = {".md": "markdown", ".rst": "restructuredtext"}

autodoc_default_options = {
    "members": True,
    "undoc-members": True,
    "show-inheritance": True,
    "member-order": "bysource",
}

html_theme = "sphinx_rtd_theme"

exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]
