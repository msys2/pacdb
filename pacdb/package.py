from __future__ import annotations

import datetime
import os
import re
import tarfile
import warnings
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import IO, TYPE_CHECKING, ClassVar, Literal, Self

from .depends import Depends, _split_depends
from .version import Version

if TYPE_CHECKING:
    from .database import Database

type _PackageEntry = dict[str, list[str]]
type DependKind = Literal[
    "depends",
    "makedepends",
    "checkdepends",
    "optdepends",
    "conflicts",
    "provides",
    "replaces",
]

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
        filename: str | os.PathLike[str] | None = None,
        fileobj: IO[bytes] | None = None,
    ) -> Self:
        """Parse metadata and file list from a ``.pkg.tar.*`` archive.

        The returned ``Package`` has ``db`` set to ``None``.
        """
        if filename is None and fileobj is None:
            raise ValueError("One of filename and fileobj must not be None")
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
                        d = {"%FILENAME%": [os.path.basename(filename)]} if filename is not None else {}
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
        if d is None:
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
    def signature(self) -> str | None:
        """Base64-encoded PGP signature (``%PGPSIG%``), or ``None``."""
        return self._get_single_entry("%PGPSIG%")

    @property
    @warnings.deprecated("Use signature instead; will be removed in 1.0.0.")
    def base64_sig(self) -> str | None:
        """Deprecated alias for :attr:`signature`."""
        return self.signature

    @property
    def build_date(self) -> datetime.datetime | None:
        """Package build timestamp as a timezone-aware UTC ``datetime``, or ``None``."""
        d = self._get_single_entry("%BUILDDATE%")
        if d is not None:
            return datetime.datetime.fromtimestamp(int(d), tz=datetime.UTC)
        return None

    @property
    @warnings.deprecated("Use build_date instead; will be removed in 1.0.0.")
    def builddate(self) -> datetime.datetime | None:
        """Deprecated alias for :attr:`build_date`."""
        return self.build_date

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
    def description(self) -> str | None:
        """Package description (``%DESC%``), or ``None``."""
        return self._get_single_entry("%DESC%")

    @property
    @warnings.deprecated("Use description instead; will be removed in 1.0.0.")
    def desc(self) -> str | None:
        """Deprecated alias for :attr:`description`."""
        return self.description

    @property
    def download_size(self) -> int | None:
        d = self._get_single_entry("%CSIZE%")
        if d is not None:
            return int(d)
        return None

    @property
    @warnings.deprecated("Use download_size instead; will be removed in 1.0.0.")
    def size(self) -> int | None:
        """Deprecated alias for :attr:`download_size`."""
        return self.download_size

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
    def installed_size(self) -> int | None:
        """Installed package size in bytes (``%ISIZE%``), or ``None``."""
        d = self._get_single_entry("%ISIZE%")
        if d is not None:
            return int(d)
        return None

    @property
    @warnings.deprecated("Use installed_size instead; will be removed in 1.0.0.")
    def isize(self) -> int | None:
        """Deprecated alias for :attr:`installed_size`."""
        return self.installed_size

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

    @property
    def url(self) -> str | None:
        return self._get_single_entry("%URL%")

    @property
    def version(self) -> Version:
        if not hasattr(self, "_version"):
            self._version = Version(self._entry["%VERSION%"][0])
        return self._version

    def reverse_depends(
        self,
        kind: DependKind = "depends",
        db: Iterable[Package] | None = None,
    ) -> list[str]:
        """Return names of packages in ``db`` (defaulting to ``self.db``) referencing this package.

        Matches when ``self.name`` or any name in ``self.provides`` appears as a key in each
        candidate's ``kind`` mapping; version constraints are intentionally ignored.
        When ``db`` is ``self.db`` and ``kind`` is a standard dependency field, a lazy,
        immutable reverse index on ``self.db`` is used (assuming ``by_name`` is not mutated).
        """
        if db is None:
            db = self.db
        if db is None:
            raise ValueError("One of db argument and self.db field must not be None")
        if self.db is not None and db is self.db and kind in _DEPEND_ATTRS:
            index = self.db._get_rdepends_index(kind)
            ret: set[str] = set(index.get(self.name, ()))
            for prov_name in self.provides:
                ret.update(index.get(prov_name, ()))
            return list(ret)
        ret = set()
        provs = self.provides.keys()
        for pkg in db:
            deps: Depends = getattr(pkg, kind)
            if self.name in deps or not provs.isdisjoint(deps.keys()):
                # TODO: check version?
                ret.add(pkg.name)
        return list(ret)

    @warnings.deprecated("Use reverse_depends() instead; will be removed in 1.0.0.")
    def compute_rdepends(
        self,
        dependattr: DependKind = "depends",
        db: Iterable[Package] | None = None,
    ) -> list[str]:
        """Deprecated alias for :meth:`reverse_depends`."""
        return self.reverse_depends(dependattr, db)

    def optional_for(self, db: Iterable[Package] | None = None) -> list[str]:
        """Return names of packages listing this package (or its provides) in ``optdepends``."""
        return self.reverse_depends("optdepends", db)

    @warnings.deprecated("Use optional_for() instead; will be removed in 1.0.0.")
    def compute_optionalfor(self, db: Iterable[Package] | None = None) -> list[str]:
        """Deprecated alias for :meth:`optional_for`."""
        return self.optional_for(db)

    def required_by(self, db: Iterable[Package] | None = None) -> list[str]:
        """Return names of packages listing this package (or its provides) in ``depends``."""
        return self.reverse_depends("depends", db)

    @warnings.deprecated("Use required_by() instead; will be removed in 1.0.0.")
    def compute_requiredby(self, db: Iterable[Package] | None = None) -> list[str]:
        """Deprecated alias for :meth:`required_by`."""
        return self.required_by(db)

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
