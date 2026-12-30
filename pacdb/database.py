import os
import tarfile
import urllib.request
from collections import defaultdict
from collections.abc import Iterator, Mapping
from io import BytesIO
from types import MappingProxyType
from typing import IO, Self

from .depends import _split_depends
from .package import _DEPEND_ATTRS, Package, _PackageEntry


class Database:
    """Pacman sync database loaded from a local file or seekable file object."""

    def __init__(
        self,
        name: str,
        filename: str | os.PathLike[str] | None = None,
        fileobj: IO[bytes] | None = None,
    ) -> None:
        super().__init__()
        self.name = name
        self.url: str | None = None
        self.byname: dict[str, _PackageEntry] = {}
        self._rdepends_index: dict[str, Mapping[str, frozenset[str]]] = {}
        packages: dict[str, list[tuple[str, bytes]]] = {}
        # Unfortunately, tarfile doesn't provide extensibility for transparent
        # decompression in the |* mode, so use :* here (and require seekable
        # fileobjs)
        with tarfile.open(name=filename, fileobj=fileobj, mode="r:*") as tar:
            for info in tar:
                package_name = info.name.split("/", 1)[0]
                infofile = tar.extractfile(info)
                if infofile is None:
                    continue
                with infofile:
                    packages.setdefault(package_name, []).append((info.name, infofile.read()))
        for infos in sorted(packages.values()):
            t = ""
            for member_name, data in sorted(infos):
                if member_name.endswith(("/desc", "/depends", "/files")):
                    t += data.decode("utf-8")
            desc = self._parse_desc(t)
            self.byname[desc["%NAME%"][0]] = desc

    @classmethod
    def from_url(cls, name: str, url: str, dbtype: str = "db") -> Self:
        """Download and parse ``<url>/<name>.<dbtype>`` into memory.

        Performs no timeout, retry, or caching; callers needing hardened downloads
        should fetch the bytes themselves and pass a seekable ``fileobj`` to ``Database``.
        """
        if not url.endswith("/"):
            url += "/"
        base_url = url
        url += f"{name}.{dbtype}"
        with urllib.request.urlopen(url) as f, BytesIO(f.read()) as b:
            db = cls(name, fileobj=b)
        db.url = base_url
        return db

    def get_pkg(self, pkgname: str) -> Package | None:
        """Return the ``Package`` named ``pkgname``, or ``None`` if absent."""
        entry = self.byname.get(pkgname)
        if entry is not None:
            return Package(self, entry)
        return None

    def _get_rdepends_index(self, dependattr: str) -> Mapping[str, frozenset[str]]:
        cached = self._rdepends_index.get(dependattr)
        if cached is not None:
            return cached
        key = _DEPEND_ATTRS[dependattr]
        raw: dict[str, set[str]] = defaultdict(set)
        for entry in self.byname.values():
            raw_deps = entry.get(key)
            if not raw_deps:
                continue
            pkg_name = entry["%NAME%"][0]
            for dep_name in _split_depends(raw_deps):
                raw[dep_name].add(pkg_name)
        index = MappingProxyType({k: frozenset(v) for k, v in raw.items()})
        self._rdepends_index[dependattr] = index
        return index

    def __iter__(self) -> Iterator[Package]:
        return (Package(self, entry) for entry in self.byname.values())

    def __len__(self) -> int:
        return len(self.byname)

    def __contains__(self, pkg_or_name: str | Package) -> bool:
        if isinstance(pkg_or_name, Package):
            return pkg_or_name.name in self.byname
        return pkg_or_name in self.byname

    def __repr__(self) -> str:
        return f"{super().__repr__()[:-1]}: {self.name}>"

    @staticmethod
    def _parse_desc(t: str) -> _PackageEntry:
        d: _PackageEntry = {}
        cat: str | None = None
        values: list[str] = []
        for raw_line in t.splitlines():
            line = raw_line.strip()
            if cat is None:
                cat = line
            elif not line:
                d[cat] = values
                cat = None
                values = []
            else:
                values.append(line)
        if cat is not None:
            d[cat] = values
        return d
