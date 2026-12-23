"""Pure-Python reader for pacman sync databases and package archives."""

from .database import Database
from .msys2 import mingw_db_by_name, msys_db_by_arch
from .package import Package
from .version import EPOCH_SEPS as EPOCH_SEPS
from .version import Version, vercmp

__all__ = [
    "Database",
    "Package",
    "Version",
    "mingw_db_by_name",
    "msys_db_by_arch",
    "vercmp",
]
