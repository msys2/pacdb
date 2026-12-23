import datetime
import os
import re
import tarfile
import urllib.request
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from io import BytesIO
from types import MappingProxyType
from typing import IO, ClassVar, Self

from .depends import Depends, _split_depends
from .version import Version

type _PackageEntry = dict[str, list[str]]

_DEPEND_ATTRS: Mapping[str, str] = MappingProxyType(
    {
        "depends": "%DEPENDS%",
        "makedepends": "%MAKEDEPENDS%",
        "checkdepends": "%CHECKDEPENDS%",
        "optdepends": "%OPTDEPENDS%",
        "conflicts": "%CONFLICTS%",
        "provides": "%PROVIDES%",
        "replaces": "%REPLACES%",
    }
)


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


class Package:
    """Metadata for a single pacman package from a ``Database`` or package archive."""

    def __init__(self, db: Database | None, entry: _PackageEntry) -> None:
        super().__init__()
        self._version: Version
        self.db = db
        self._entry = entry

    @classmethod
    def from_file(
        cls,
        filename: str | os.PathLike[str],
        fileobj: IO[bytes] | None = None,
    ) -> Self:
        """Parse metadata and file list from a ``.pkg.tar.*`` archive.

        The returned ``Package`` has ``db`` set to ``None``.
        """
        files: set[str] = set()
        d: _PackageEntry | None = None
        # Unfortunately, tarfile doesn't provide extensibility for transparent
        # decompression in the |* mode, so use :* here (and require seekable
        # fileobjs)
        with tarfile.open(name=filename, fileobj=fileobj, mode="r:*") as tar:
            for info in tar:
                if info.name == ".PKGINFO":
                    infofile = tar.extractfile(info)
                    if infofile is None:
                        raise RuntimeError("Unable to extract .PKGINFO from package")
                    with infofile:
                        d = {"%FILENAME%": [os.path.basename(filename)]}
                        for raw_line in infofile.read().decode("utf-8").splitlines():
                            line = raw_line.strip()
                            if line.startswith("#"):
                                continue
                            var, val = line.split(" = ", 1)
                            val = re.sub(r"\s+", " ", val)
                            if var in cls._PKGINFO_MAPPING:
                                d.setdefault(cls._PKGINFO_MAPPING[var], []).append(val)
                elif not info.name.startswith("."):
                    if info.isdir():
                        files.add(info.name + "/")
                    else:
                        files.add(info.name)
        if not d:
            raise RuntimeError("No .PKGINFO file in package")

        d["%FILES%"] = sorted(files)
        return cls(None, d)

    def __str__(self) -> str:
        return f"{self.name}-{self.version}"

    def __repr__(self) -> str:
        return f"{super().__repr__()[:-1]}: {self} from {self.db}>"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Package):
            return self.name == other.name and self.version == other.version
        return NotImplemented

    def __lt__(self, other: object) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) < (other.name, other.version)
        return NotImplemented

    def __le__(self, other: object) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) <= (other.name, other.version)
        return NotImplemented

    def __gt__(self, other: object) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) > (other.name, other.version)
        return NotImplemented

    def __ge__(self, other: object) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) >= (other.name, other.version)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.name, self.version))

    def _get_list_entry(self, name: str) -> list[str]:
        return self._entry.get(name, [])

    def _get_single_entry(self, name: str) -> str | None:
        return self._entry.get(name, (None,))[0]

    @property
    def arch(self) -> str | None:
        return self._get_single_entry("%ARCH%")

    @property
    def base(self) -> str | None:
        """Split-package base name, or ``None`` when ``%BASE%`` is absent (use ``name``)."""
        return self._get_single_entry("%BASE%")

    @property
    def base64_sig(self) -> str | None:
        return self._get_single_entry("%PGPSIG%")

    @property
    def builddate(self) -> datetime.datetime | None:
        """Package build timestamp as a timezone-aware UTC ``datetime``, or ``None``."""
        d = self._get_single_entry("%BUILDDATE%")
        if d is not None:
            return datetime.datetime.fromtimestamp(int(d), tz=datetime.UTC)
        return None

    @property
    def checkdepends(self) -> Depends:
        return _split_depends(self._get_list_entry("%CHECKDEPENDS%"))

    @property
    def conflicts(self) -> Depends:
        return _split_depends(self._get_list_entry("%CONFLICTS%"))

    @property
    def depends(self) -> Depends:
        return _split_depends(self._get_list_entry("%DEPENDS%"))

    @property
    def desc(self) -> str | None:
        return self._get_single_entry("%DESC%")

    @property
    def download_size(self) -> int | None:
        d = self._get_single_entry("%CSIZE%")
        if d is not None:
            return int(d)
        return None

    @property
    def filename(self) -> str:
        return self._entry["%FILENAME%"][0]

    @property
    def files(self) -> list[str]:
        return self._get_list_entry("%FILES%")

    @property
    def groups(self) -> list[str]:
        return self._get_list_entry("%GROUPS%")

    @property
    def isize(self) -> int | None:
        d = self._get_single_entry("%ISIZE%")
        if d is not None:
            return int(d)
        return None

    @property
    def licenses(self) -> list[str]:
        return self._get_list_entry("%LICENSE%")

    @property
    def makedepends(self) -> Depends:
        return _split_depends(self._get_list_entry("%MAKEDEPENDS%"))

    @property
    def md5sum(self) -> str | None:
        return self._get_single_entry("%MD5SUM%")

    @property
    def name(self) -> str:
        return self._entry["%NAME%"][0]

    @property
    def optdepends(self) -> Depends:
        return _split_depends(self._get_list_entry("%OPTDEPENDS%"))

    @property
    def packager(self) -> str | None:
        return self._get_single_entry("%PACKAGER%")

    @property
    def provides(self) -> Depends:
        return _split_depends(self._get_list_entry("%PROVIDES%"))

    @property
    def replaces(self) -> Depends:
        return _split_depends(self._get_list_entry("%REPLACES%"))

    @property
    def sha256sum(self) -> str | None:
        return self._get_single_entry("%SHA256SUM%")

    size = download_size

    @property
    def url(self) -> str | None:
        return self._get_single_entry("%URL%")

    @property
    def version(self) -> Version:
        if not hasattr(self, "_version"):
            self._version = Version(self._entry["%VERSION%"][0])
        return self._version

    def compute_rdepends(
        self,
        dependattr: str = "depends",
        db: Iterable[Package] | None = None,
    ) -> list[str]:
        """Return names of packages in ``db`` (defaulting to ``self.db``) referencing this package.

        Matches when ``self.name`` or any name in ``self.provides`` appears as a key in each
        candidate's ``dependattr`` mapping; version constraints are intentionally ignored.
        When ``db`` is ``self.db`` and ``dependattr`` is a standard dependency field, a lazy,
        immutable reverse index on ``self.db`` is used (assuming ``byname`` is not mutated).
        """
        db = db or self.db
        if not db:
            raise ValueError("One of db argument and self.db field must not be None")
        if self.db is not None and db is self.db and dependattr in _DEPEND_ATTRS:
            index = self.db._get_rdepends_index(dependattr)
            ret: set[str] = set(index.get(self.name, ()))
            for prov_name in self.provides:
                ret.update(index.get(prov_name, ()))
            return list(ret)
        ret = set()
        provs = self.provides.keys()
        for pkg in db:
            deps: Depends = getattr(pkg, dependattr)
            if self.name in deps or not provs.isdisjoint(deps.keys()):
                # TODO: check version?
                ret.add(pkg.name)
        return list(ret)

    def compute_optionalfor(self, db: Iterable[Package] | None = None) -> list[str]:
        """Return names of packages listing this package (or its provides) in ``optdepends``."""
        return self.compute_rdepends("optdepends", db)

    def compute_requiredby(self, db: Iterable[Package] | None = None) -> list[str]:
        """Return names of packages listing this package (or its provides) in ``depends``."""
        return self.compute_rdepends("depends", db)

    _PKGINFO_MAPPING: ClassVar[Mapping[str, str]] = MappingProxyType(
        {
            "group": "%GROUPS%",
            "license": "%LICENSE%",
            "replaces": "%REPLACES%",
            "depend": "%DEPENDS%",
            "conflict": "%CONFLICTS%",
            "provides": "%PROVIDES%",
            "optdepend": "%OPTDEPENDS%",
            "makedepend": "%MAKEDEPENDS%",
            "checkdepend": "%CHECKDEPENDS%",
            "pkgname": "%NAME%",
            "pkgbase": "%BASE%",
            "pkgver": "%VERSION%",
            "pkgdesc": "%DESC%",
            "size": "%ISIZE%",
            "url": "%URL%",
            "arch": "%ARCH%",
            "builddate": "%BUILDDATE%",
            "packager": "%PACKAGER%",
        }
    )


def mingw_db_by_name(name: str, dbtype: str = "db") -> Database:
    """Download an MSYS2 mingw sync database (e.g. ``"ucrt64"``, ``"clang64"``)."""
    return Database.from_url(name, f"https://mirror.msys2.org/mingw/{name}", dbtype)


def msys_db_by_arch(arch: str = "x86_64", dbtype: str = "db") -> Database:
    """Download an MSYS2 runtime sync database for ``arch``."""
    return Database.from_url("msys", f"https://mirror.msys2.org/msys/{arch}", dbtype)
