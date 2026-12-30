import re
from functools import cached_property
from typing import NamedTuple

from .version import Version

_DEPENDRE = re.compile(r"([^<>=]+)(?:(<=|>=|<|>|=)(.*))?")


class _DependEntryBase(NamedTuple):
    name: str
    mod: str | None
    version_str: str | None
    desc: str | None


class DependEntry(_DependEntryBase):
    """Parsed dependency entry with optional version constraint and description."""

    @property
    def operator(self) -> str | None:
        """Version comparison operator (``<=``, ``>=``, ``<``, ``>``, ``=``), or ``None``."""
        return self.mod

    @property
    def description(self) -> str | None:
        """Optional dependency description (for ``optdepends``), or ``None``."""
        return self.desc

    @cached_property
    def version(self) -> Version | None:
        """Parsed ``Version`` for ``version_str``, or ``None`` when unversioned."""
        if self.version_str is not None:
            return Version(self.version_str)
        return None


type Depends = dict[str, set[DependEntry]]


def _split_depends(deps: list[str]) -> Depends:
    r: Depends = {}
    for d in deps:
        e = d.split(": ", 1)
        desc = e[1] if len(e) > 1 else None
        match = _DEPENDRE.fullmatch(e[0])
        if match is None:
            raise ValueError(f"Invalid dependency specification: {d!r}")
        name, mod, version_str = match.groups()
        entry = DependEntry(name, mod, version_str, desc)
        r.setdefault(entry.name, set()).add(entry)
    return r
