"""Read text results from the Paseo workspace through directory-relative file descriptors."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat


ROOT = Path("/workspace/AI_workspace")
PREVIEW_BYTES = 64 * 1024


def allowed_name(name):
    return bool(name and not name.startswith(".") and name.casefold() != "agents.md"
                and "/" not in name and "\\" not in name
                and name.isprintable())


def is_document(name):
    return allowed_name(name) and name.casefold().endswith((".md", ".txt"))


@contextmanager
def directory(folder, root):
    parts = folder.split("/") if folder else []
    if not all(allowed_name(part) for part in parts):
        raise ValueError("Invalid folder")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    descriptor = os.open(root, flags)
    try:
        for part in parts:
            child = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def list_results(folder, root=ROOT):
    folders, files = [], []
    with directory(folder, root) as parent, os.scandir(parent) as entries:
        for entry in entries:
            if not allowed_name(entry.name):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    folders.append(entry.name)
                elif is_document(entry.name):
                    details = entry.stat(follow_symlinks=False)
                    if stat.S_ISREG(details.st_mode) and details.st_nlink == 1:
                        files.append({"name": entry.name, "size": details.st_size, "modified": details.st_mtime})
            except (FileNotFoundError, PermissionError):
                continue
    return {"folders": sorted(folders, key=str.casefold),
            "files": sorted(files, key=lambda row: (-row["modified"], row["name"]))}


@contextmanager
def open_result(folder, name, root=ROOT):
    if not is_document(name):
        raise ValueError("Invalid file name")
    with directory(folder, root) as parent:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(name, flags, dir_fd=parent)
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
                raise FileNotFoundError("Not a workspace document")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                yield stream, details.st_size
        finally:
            os.close(descriptor)
