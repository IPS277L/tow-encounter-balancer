"""Scoped test directories using ordinary workspace permissions on Windows."""
from contextlib import contextmanager
from pathlib import Path
import shutil
from uuid import uuid4


@contextmanager
def workspace_temp_directory(prefix="towr-test-"):
    if not prefix or any(char in prefix for char in ("/", "\\", ":")):
        raise ValueError("test directory prefix must be a plain name")
    workspace = Path(__file__).resolve().parents[2]
    cache = (workspace / ".cache").resolve()
    if cache.parent != workspace:
        raise ValueError("test cache left the workspace")
    cache.mkdir(exist_ok=True)
    directory = cache / (prefix + uuid4().hex)
    directory.mkdir()
    try:
        yield directory
    finally:
        # Never recursively delete a redirected or non-task directory.
        target = directory.resolve()
        if target != directory or target.parent != cache or target == cache:
            raise ValueError("test cleanup target left the workspace cache")
        shutil.rmtree(target)
