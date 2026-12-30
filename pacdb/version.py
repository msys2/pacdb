import enum
import re
import warnings
from collections.abc import Iterator
from itertools import zip_longest
from typing import Self

# Arch uses ':', MSYS2 uses '~'
EPOCH_SEPS: frozenset[str] = frozenset(":~")


class _ExtentType(enum.Enum):
    DIGIT = 1
    ALPHA = 2
    OTHER = 3


class Version:
    """Pacman package version supporting Arch (``:``) and MSYS2 (``~``) epoch separators."""

    ver: str | None
    evr: tuple[str, str, str | None] | None

    def __init__(self, ver: str | Version | None) -> None:
        super().__init__()
        if isinstance(ver, Version):
            self.ver, self.evr = ver.ver, ver.evr
        elif ver is None:
            self.ver, self.evr = None, None
        else:
            self.ver = ver
            m = re.split(r"(\D)", ver, maxsplit=1)
            if len(m) == 3 and m[1] in EPOCH_SEPS:
                e = m[0] or "0"
                ver = m[2]
            else:
                e = "0"

            r: str | None = None
            rs = ver.rsplit("-", 1)
            if len(rs) == 2:
                ver, r = rs

            self.evr = (e, ver, r)

    def __str__(self) -> str:
        return str(self.ver)

    def __repr__(self) -> str:
        return f"Version({self.canonicalize()!r})"

    @classmethod
    def _get_type(cls, c: str) -> _ExtentType:
        assert c
        if c.isdigit():
            return _ExtentType.DIGIT
        if c.isalpha():
            return _ExtentType.ALPHA
        return _ExtentType.OTHER

    @classmethod
    def _parse(cls, v: str) -> Iterator[tuple[str, _ExtentType]]:
        current = ""
        current_type = _ExtentType.OTHER
        for c in v:
            if not current:
                current += c
                current_type = cls._get_type(current)
            else:
                ctype = cls._get_type(c)
                if ctype is current_type:
                    current += c
                else:
                    yield (current, current_type)
                    current, current_type = c, ctype

        if current:
            yield (current, current_type)

    @classmethod
    def _compare_segment(cls, v1: str, v2: str) -> int:
        def cmp(a: int, b: int) -> int:
            return (a > b) - (a < b)

        def cmp_str(a: str, b: str) -> int:
            return (a > b) - (a < b)

        for (p1, t1), (p2, t2) in zip_longest(cls._parse(v1), cls._parse(v2), fillvalue=(None, None)):
            if p1 is None:
                if t2 is _ExtentType.ALPHA:
                    return 1
                return -1
            if p2 is None:
                if t1 is _ExtentType.ALPHA:
                    return -1
                return 1

            if t1 is not t2:
                if t1 is _ExtentType.DIGIT:
                    return 1
                if t2 is _ExtentType.DIGIT:
                    return -1
                if t1 is _ExtentType.OTHER:
                    return 1
                if t2 is _ExtentType.OTHER:
                    return -1
            elif t1 is _ExtentType.OTHER:
                ret = cmp(len(p1), len(p2))
                if ret != 0:
                    return ret
            elif t1 is _ExtentType.DIGIT:
                ret = cmp(int(p1), int(p2))
                if ret != 0:
                    return ret
            elif t1 is _ExtentType.ALPHA:
                ret = cmp_str(p1, p2)
                if ret != 0:
                    return ret

        return 0

    def compare(self, other: Self | Version | str | None) -> int:
        """Compare this version to ``other``, returning ``-1``, ``0``, or ``1``."""
        if isinstance(other, Version):
            if self.ver == other.ver:
                return 0
        elif isinstance(other, str):
            if self.ver == other:
                return 0
            other = Version(other)
        elif other is None:
            return 1 if self.ver is not None else 0
        else:
            return NotImplemented

        if self.evr == other.evr:
            return 0
        if self.evr is None:
            return -1
        if other.evr is None:
            return 1

        ret = self._compare_segment(self.evr[0], other.evr[0])
        if ret == 0:
            ret = self._compare_segment(self.evr[1], other.evr[1])
            if ret == 0 and self.evr[2] is not None and other.evr[2] is not None:
                ret = self._compare_segment(self.evr[2], other.evr[2])

        return ret

    @warnings.deprecated("Use compare() instead; will be removed in 1.0.0.")
    def vercmp(self, other: Self | Version | str | None) -> int:
        """Deprecated alias for :meth:`compare`."""
        return self.compare(other)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, (str, Version, type(None))):
            return NotImplemented
        return self.compare(other) < 0

    def __le__(self, other: object) -> bool:
        if not isinstance(other, (str, Version, type(None))):
            return NotImplemented
        return self.compare(other) <= 0

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (str, Version, type(None))):
            return NotImplemented
        return self.compare(other) == 0

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, (str, Version, type(None))):
            return NotImplemented
        return self.compare(other) > 0

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, (str, Version, type(None))):
            return NotImplemented
        return self.compare(other) >= 0

    def __bool__(self) -> bool:
        return self.evr is not None

    def __hash__(self) -> int:
        return hash(self.canonicalize())

    @classmethod
    def _canonicalize_part(cls, part: str) -> str:
        out = ""
        for p, t in cls._parse(part):
            if t is _ExtentType.OTHER:
                out += "."
            elif t is _ExtentType.DIGIT:
                out += p.lstrip("0") or "0"
            else:
                out += p
        return out

    def canonicalize(self, epochsep: str = ":") -> str | None:
        """Return a normalized version string using ``epochsep``, or ``None`` if unset."""
        if self.evr is None:
            return None

        epoch = self.evr[0].lstrip("0")
        v = epoch + epochsep if epoch else ""
        v += self._canonicalize_part(self.evr[1])

        if self.evr[2] is not None:
            v += "-" + self._canonicalize_part(self.evr[2])

        return v


def compare_versions(v1: str, v2: str) -> int:
    """Compare two pacman version strings, returning ``-1``, ``0``, or ``1``."""
    return Version(v1).compare(v2)


@warnings.deprecated("Use compare_versions() instead; will be removed in 1.0.0.")
def vercmp(v1: str, v2: str) -> int:
    """Deprecated alias for :func:`compare_versions`."""
    return compare_versions(v1, v2)
