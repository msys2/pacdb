import re
from collections import namedtuple
from typing import Dict, List, Optional, Set

from .version import Version

_DEPENDRE = re.compile(r'([^<>=]+)(?:(<=|>=|<|>|=)(.*))?')


class DependEntry(namedtuple('DependEntry', ['name', 'mod', 'version_str', 'desc'])):
    _version: Optional[Version]

    @property
    def version(self) -> Optional[Version]:
        if not hasattr(self, '_version'):
            if self.version_str is not None:
                self._version = Version(self.version_str)
            else:
                self._version = None
        return self._version


Depends = Dict[str, Set[DependEntry]]


def _split_depends(deps: List[str]) -> Depends:
    r: Depends = {}
    for d in deps:
        e = d.rsplit(': ', 1)
        desc = e[1] if len(e) > 1 else None
        entry = DependEntry(*_DEPENDRE.fullmatch(e[0]).groups(), desc) # type: ignore
        r.setdefault(entry.name, set()).add(entry)
    return r
