"""Shared builders for synthetic pacman sync databases and package archives."""

from __future__ import annotations

import io
import tarfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

EntryFields = Mapping[str, Sequence[str]]
Compression = Literal["zst", "gz", "bz2", "xz", ""]


def _write_mode(compression: Compression) -> Literal["w", "w:gz", "w:bz2", "w:xz", "w:zst"]:
    match compression:
        case "zst":
            return "w:zst"
        case "gz":
            return "w:gz"
        case "bz2":
            return "w:bz2"
        case "xz":
            return "w:xz"
        case "":
            return "w"


def format_desc(fields: EntryFields) -> bytes:
    """Serialize pacman desc/depends/files sections into UTF-8 bytes."""
    chunks: list[str] = []
    for key, values in fields.items():
        chunks.append(f"%{key}%\n")
        for value in values:
            chunks.append(f"{value}\n")
        chunks.append("\n")
    return "".join(chunks).encode("utf-8")


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def build_sync_db(
    packages: Sequence[Mapping[str, EntryFields]],
    *,
    compression: Compression = "zst",
) -> io.BytesIO:
    """Build a seekable in-memory pacman sync database tarball.

    Each item in ``packages`` maps archive member name (e.g. ``"desc"``,
    ``"depends"``, ``"files"``) to section fields. ``"desc"`` must include
    ``NAME`` and ``VERSION``.
    """
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=_write_mode(compression)) as tar:
        for sections in packages:
            desc = sections["desc"]
            dirname = f"{desc['NAME'][0]}-{desc['VERSION'][0]}"
            for member_name, fields in sections.items():
                _add_bytes(tar, f"{dirname}/{member_name}", format_desc(fields))
    buf.seek(0)
    return buf


def write_sync_db(
    path: Path,
    packages: Sequence[Mapping[str, EntryFields]],
    *,
    compression: Compression = "zst",
) -> Path:
    """Write a synthetic pacman sync database tarball to ``path``."""
    data = build_sync_db(packages, compression=compression)
    path.write_bytes(data.getvalue())
    return path


def build_package_archive(
    pkginfo: Sequence[tuple[str, str]] | None,
    *,
    files: Mapping[str, bytes] | None = None,
    dirs: Sequence[str] = (),
    extra_dotfiles: Mapping[str, bytes] | None = None,
    compression: Compression = "zst",
) -> io.BytesIO:
    """Build a seekable in-memory pacman package archive (``.pkg.tar.*``)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=_write_mode(compression)) as tar:
        if pkginfo is not None:
            lines = ["# Generated synthetic PKGINFO", *(f"{k} = {v}" for k, v in pkginfo)]
            _add_bytes(tar, ".PKGINFO", ("\n".join(lines) + "\n").encode("utf-8"))
        for dot_name, dot_data in (extra_dotfiles or {}).items():
            _add_bytes(tar, dot_name, dot_data)
        for dirname in dirs:
            dir_info = tarfile.TarInfo(name=dirname.rstrip("/"))
            dir_info.type = tarfile.DIRTYPE
            dir_info.mode = 0o755
            tar.addfile(dir_info)
        for file_name, file_data in (files or {}).items():
            _add_bytes(tar, file_name, file_data)
    buf.seek(0)
    return buf
