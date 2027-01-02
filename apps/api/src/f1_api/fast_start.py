"""Starts the API on Vercel without translating a thousand Python files first.

Python normally keeps each file's translation (`__pycache__`). Vercel leaves those out of a
function and can't write new ones, so every start translated everything again: 2.2 of 3.7 seconds of
processor time. The build command therefore packs them into one file (`pack`), and `use` takes them
from there. Without that file, or with one from another Python, everything works as usual, slower.
"""

import importlib.util
import marshal
import sys
from importlib.machinery import (
    BYTECODE_SUFFIXES,
    EXTENSION_SUFFIXES,
    SOURCE_SUFFIXES,
    ExtensionFileLoader,
    FileFinder,
    SourceFileLoader,
    SourcelessFileLoader,
)
from pathlib import Path
from types import CodeType

MAGIC = importlib.util.MAGIC_NUMBER


def pack(packages: Path, file: Path) -> int:
    """Writes the translation of every module loaded so far from `packages`. Returns how many."""
    found: dict[str, bytes] = {}
    for module in list(sys.modules.values()):
        source = getattr(module, "__file__", None)
        if not source or not source.endswith(".py"):
            continue
        path = Path(source)
        if path.is_relative_to(packages):
            name = str(path.relative_to(packages))
            # The name is what an error message shows, so no path of the build machine.
            found[name] = marshal.dumps(
                compile(path.read_bytes(), name, "exec", dont_inherit=True, optimize=0)
            )
    file.write_bytes(MAGIC + marshal.dumps(found))
    return len(found)


def use(packages: Path, file: Path) -> bool:
    """From now on, modules in `packages` come from `file` where it has them."""
    try:
        data = file.read_bytes()
    except OSError:
        return False
    if not data.startswith(MAGIC):
        return False
    # Our own build wrote it, next to the code that it stands for.
    found: dict[str, bytes] = marshal.loads(data[len(MAGIC) :])  # noqa: S302
    root = str(packages)

    class Packed(SourceFileLoader):
        def get_code(self, fullname: str) -> CodeType | None:
            code = found.pop(self.path[len(root) + 1 :], None)
            if code is None:
                return super().get_code(fullname)
            loaded: CodeType = marshal.loads(code)  # noqa: S302
            return loaded

    def finder(folder: str) -> FileFinder:
        if folder != root and not folder.startswith(root + "/"):
            raise ImportError
        return FileFinder(
            folder,
            (ExtensionFileLoader, EXTENSION_SUFFIXES),
            (Packed, SOURCE_SUFFIXES),
            (SourcelessFileLoader, BYTECODE_SUFFIXES),
        )

    sys.path_hooks.insert(0, finder)
    for folder in [f for f in sys.path_importer_cache if f == root or f.startswith(root + "/")]:
        del sys.path_importer_cache[folder]
    return True
