"""h5-shipcheck: pre-publish checks for HTML5 mini-games."""

__version__ = "0.1.0"

from .checks import Finding, Report, scan_path

__all__ = ["Finding", "Report", "scan_path", "__version__"]
