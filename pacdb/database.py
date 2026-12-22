import datetime
import os
import re
import sys
import tarfile
from typing import Dict, Iterable, Iterator, List, Optional, Set, Tuple, Union

from .depends import Depends, _split_depends
from .version import Version

_PackageEntry = Dict[str, List[str]]


class Database(object):
    def __init__(self, name: str, filename=None, fileobj=None):
        super(Database, self).__init__()
        self.name = name
        self.url: Optional[str] = None
        self.byname: Dict[str, _PackageEntry] = {}
        packages: Dict[str, List[Tuple[str, bytes]]] = {}
        # Unfortunately, tarfile doesn't provide exensiblity for transparent
        # decompression in the |* mode, so use :* here (and require seekable
        # fileobjs)
        with tarfile.open(name=filename, fileobj=fileobj, mode="r:*") as tar:
            for info in tar:
                package_name = info.name.split("/", 1)[0]
                infofile = tar.extractfile(info)
                if infofile is None:
                    continue
                with infofile:
                    packages.setdefault(package_name, []).append(
                        (info.name, infofile.read()))
        for package_name, infos in sorted(packages.items()):
            t = ""
            for name, data in sorted(infos):
                if name.endswith("/desc"):
                    t += data.decode("utf-8")
                elif name.endswith("/depends"):
                    t += data.decode("utf-8")
                elif name.endswith("/files"):
                    t += data.decode("utf-8")
            desc = self._parse_desc(t)
            self.byname[desc['%NAME%'][0]] = desc

    @classmethod
    def from_url(cls, name: str, url: str, dbtype: str="db") -> "Database":
        from urllib.request import urlopen
        from io import BytesIO
        if url[-1] != '/':
            url += '/'
        base_url = url
        url += ".".join((name, dbtype))
        with urlopen(url) as f, \
             BytesIO(f.read()) as b:
            db = cls(name, fileobj=b)
        db.url = base_url
        return db

    def get_pkg(self, pkgname: str) -> Optional["Package"]:
        entry = self.byname.get(pkgname)
        if entry is not None:
            return Package(self, entry)
        return None

    def __iter__(self) -> Iterator["Package"]:
        return (Package(self, entry) for entry in self.byname.values())

    def __contains__(self, pkg_or_name: Union[str, "Package"]) -> bool:
        if isinstance(pkg_or_name, Package):
            return pkg_or_name.name in self.byname
        else:
            return pkg_or_name in self.byname

    def __repr__(self) -> str:
        return super(Database, self).__repr__()[:-1] + f": {self.name}>"

    @staticmethod
    def _parse_desc(t: str) -> _PackageEntry:
        d: _PackageEntry = {}
        cat = None
        values: List[str] = []
        for l in t.splitlines():
            l = l.strip()
            if cat is None:
                cat = l
            elif not l:
                d[cat] = values
                cat = None
                values = []
            else:
                values.append(l)
        if cat is not None:
            d[cat] = values
        return d


class Package(object):
    def __init__(self, db: Optional[Database], entry: _PackageEntry):
        super(Package, self).__init__()
        self._version: Version
        self.db = db
        self._entry = entry

    @classmethod
    def from_file(cls, filename, fileobj=None) -> "Package":
        files = set()
        d: Optional[_PackageEntry] = None
        # Unfortunately, tarfile doesn't provide exensiblity for transparent
        # decompression in the |* mode, so use :* here (and require seekable
        # fileobjs)
        with tarfile.open(name=filename, fileobj=fileobj, mode="r:*") as tar:
            for info in tar:
                if info.name == ".PKGINFO":
                    infofile = tar.extractfile(info)
                    if infofile is None:
                        raise RuntimeError("Unable to extract .PKGINFO from package")
                    with infofile:
                        d = {'%FILENAME%': [os.path.basename(filename)]}
                        for line in infofile.read().decode("utf-8").splitlines():
                            line = line.strip()
                            if line.startswith('#'):
                                continue
                            var, val = line.split(" = ", 1)
                            val = re.sub(r'\s+', ' ', val)
                            if var in cls._PKGINFO_MAPPING:
                                d.setdefault(cls._PKGINFO_MAPPING[var], []).append(val)
                elif not info.name.startswith('.'):
                    if info.isdir():
                        files.add(info.name + '/')
                    else:
                        files.add(info.name)
        if not d:
            raise RuntimeError("No .PKGINFO file in package")

        d['%FILES%'] = sorted(files)
        return cls(None, d)

    def __str__(self) -> str:
        return "-".join((self.name, str(self.version)))

    def __repr__(self) -> str:
        return super(Package, self).__repr__()[:-1] + f": {str(self)} from {str(self.db)}>"

    def __eq__(self, other) -> bool:
        if isinstance(other, Package):
            return self.name == other.name and self.version == other.version
        return NotImplemented

    def __lt__(self, other) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) < (other.name, other.version)
        return NotImplemented

    def __le__(self, other) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) <= (other.name, other.version)
        return NotImplemented

    def __gt__(self, other) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) > (other.name, other.version)
        return NotImplemented

    def __ge__(self, other) -> bool:
        if isinstance(other, Package):
            return (self.name, self.version) >= (other.name, other.version)
        return NotImplemented

    # this should actually be impossible due to type annotations
    if sys.version_info[0] < 3:
        def __ne__(self, other):
            if isinstance(other, Package):
                return not self == other
            return NotImplemented

    def __hash__(self):
        return hash((self.name, self.version))

    def _get_list_entry(self, name: str) -> List[str]:
        return self._entry.get(name, list())

    def _get_single_entry(self, name: str) -> Optional[str]:
        return self._entry.get(name, (None,))[0]

    @property
    def arch(self) -> Optional[str]:
        return self._get_single_entry('%ARCH%')

    @property
    def base(self) -> Optional[str]:
        return self._get_single_entry('%BASE%')

    @property
    def base64_sig(self) -> Optional[str]:
        return self._get_single_entry('%PGPSIG%')

    @property
    def builddate(self) -> Optional[datetime.datetime]:
        d = self._get_single_entry('%BUILDDATE%')
        if d is not None:
            return datetime.datetime.utcfromtimestamp(int(d))
        return None

    @property
    def checkdepends(self) -> Depends:
        return _split_depends(self._get_list_entry('%CHECKDEPENDS%'))

    @property
    def conflicts(self) -> Depends:
        return _split_depends(self._get_list_entry('%CONFLICTS%'))

    @property
    def depends(self) -> Depends:
        return _split_depends(self._get_list_entry('%DEPENDS%'))

    @property
    def desc(self) -> Optional[str]:
        return self._get_single_entry('%DESC%')

    @property
    def download_size(self) -> Optional[int]:
        d = self._get_single_entry('%CSIZE%')
        if d is not None:
            return int(d)
        return None

    @property
    def filename(self) -> str:
        return self._entry['%FILENAME%'][0]

    @property
    def files(self) -> List[str]:
        return self._get_list_entry('%FILES%')

    @property
    def groups(self) -> List[str]:
        return self._get_list_entry('%GROUPS%')

    @property
    def isize(self) -> Optional[int]:
        d = self._get_single_entry('%ISIZE%')
        if d is not None:
            return int(d)
        return None

    @property
    def licenses(self) -> List[str]:
        return self._get_list_entry('%LICENSE%')

    @property
    def makedepends(self) -> Depends:
        return _split_depends(self._get_list_entry('%MAKEDEPENDS%'))

    @property
    def md5sum(self) -> Optional[str]:
        return self._get_single_entry('%MD5SUM%')

    @property
    def name(self) -> str:
        return self._entry['%NAME%'][0]

    @property
    def optdepends(self) -> Depends:
        return _split_depends(self._get_list_entry('%OPTDEPENDS%'))

    @property
    def packager(self) -> Optional[str]:
        return self._get_single_entry('%PACKAGER%')

    @property
    def provides(self) -> Depends:
        return _split_depends(self._get_list_entry('%PROVIDES%'))

    @property
    def replaces(self) -> Depends:
        return _split_depends(self._get_list_entry('%REPLACES%'))

    @property
    def sha256sum(self) -> Optional[str]:
        return self._get_single_entry('%SHA256SUM%')

    size = download_size

    @property
    def url(self) -> Optional[str]:
        return self._get_single_entry('%URL%')

    @property
    def version(self) -> Version:
        if not hasattr(self, '_version'):
            self._version = Version(self._entry['%VERSION%'][0])
        return self._version

    def compute_rdepends(self, dependattr: str='depends',
                            db: Optional[Iterable["Package"]] = None) -> List[str]:
        db = db or self.db
        if not db:
            raise ValueError("One of db argument and self.db field must not be None")
        ret: Set[str] = set()
        provs = self.provides.keys()
        for pkg in db:
            deps: Depends = getattr(pkg, dependattr)
            if self.name in deps or not provs.isdisjoint(deps.keys()): # pylint: disable=no-member
                # TODO: check version?
                ret.add(pkg.name)
        return list(ret)

    def compute_optionalfor(self, db: Optional[Iterable["Package"]] = None) -> List[str]:
        return self.compute_rdepends('optdepends', db)

    def compute_requiredby(self, db: Optional[Iterable["Package"]] = None) -> List[str]:
        return self.compute_rdepends('depends', db)

    _PKGINFO_MAPPING = {
        'group':        '%GROUPS%',
        'license':      '%LICENSE%',
        'replaces':     '%REPLACES%',
        'depend':       '%DEPENDS%',
        'conflict':     '%CONFLICTS%',
        'provides':     '%PROVIDES%',
        'optdepend':    '%OPTDEPENDS%',
        'makedepend':   '%MAKEDEPENDS%',
        'checkdepend':  '%CHECKDEPENDS%',
        'pkgname':      '%NAME%',
        'pkgbase':      '%BASE%',
        'pkgver':       '%VERSION%',
        'pkgdesc':      '%DESC%',
        'size':         '%ISIZE%',
        'url':          '%URL%',
        'arch':         '%ARCH%',
        'builddate':    '%BUILDDATE%',
        'packager':     '%PACKAGER%',
    }


def mingw_db_by_name(name: str, dbtype: str="db") -> Database:
    return Database.from_url(name, 'https://mirror.msys2.org/mingw/{}'.format(name), dbtype)


def msys_db_by_arch(arch: str='x86_64', dbtype: str="db") -> Database:
    return Database.from_url('msys', 'https://mirror.msys2.org/msys/{}'.format(arch), dbtype)
