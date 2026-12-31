"""The workspace's designs for the launcher page: list the .vixl files, preview them and save a copy to share.

Read-only towards the documents: nothing here writes a .vixl file. A copy gets a new name beside its document and
never replaces a file.
"""

from collections import OrderedDict
import io
import os
from pathlib import Path
import threading

MAX_DOCUMENTS = 500
MAX_ENTRIES = 20_000  # Files and folders looked at in one listing, so a huge folder cannot hang the page.
SKIPPED = {"node_modules", "__pycache__", "venv"}
MAX_WIDTH = 2000
FORMATS = {"png": "PNG image", "svg": "SVG drawing", "pdf": "PDF", "pptx": "PowerPoint"}


def listing(folder):
    """The .vixl files under ``folder``, newest first. Hidden folders and links to folders are not entered."""
    folder, found, seen = Path(folder), [], 0
    for root, folders, files in os.walk(folder, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name not in SKIPPED)
        seen += len(folders) + len(files)
        for name in files:
            if name.startswith(".") or not name.lower().endswith(".vixl"):
                continue
            path = Path(root) / name
            try:
                if not path.is_file():
                    continue
                stat = path.stat()
            except OSError:
                continue
            relative = path.relative_to(folder)
            found.append({"path": relative.as_posix(), "name": path.stem,
                          "folder": "" if relative.parent == Path(".") else relative.parent.as_posix(),
                          "modified": stat.st_mtime, "bytes": stat.st_size})
        if seen > MAX_ENTRIES:
            break
    found.sort(key=lambda item: (-item["modified"], item["path"]))
    return {"documents": found[:MAX_DOCUMENTS], "truncated": seen > MAX_ENTRIES or len(found) > MAX_DOCUMENTS}


def resolve(folder, relative):
    """The document ``relative`` names inside ``folder``; anything outside it, through a link or not, is refused."""
    from ...errors import require

    require(isinstance(relative, str) and relative and "\0" not in relative, "Choose a design", "invalid_input",
            field="path")
    folder = Path(folder).resolve()
    path = (folder / relative).resolve()
    require(path.is_relative_to(folder) and path.suffix.lower() == ".vixl", "That is not a design in this workspace",
            "forbidden", field="path")
    require(path.is_file(), "That design is no longer there", "not_found", field="path")
    return path


def free_name(path):
    """``path``, or the first of ``name-2``, ``name-3`` … that does not exist."""
    candidate, number = path, 1
    while candidate.exists():
        number += 1
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
    return candidate


class Documents:
    """Loads and renders documents for the page, one at a time, keeping the latest few."""

    LOADED = 4
    PREVIEWS = 80

    def __init__(self, limits=None):
        self.limits = limits
        self._loaded, self._previews = OrderedDict(), OrderedDict()
        self._lock = threading.RLock()

    def _load(self, path):
        from ...fileio import stamp
        from ...project import Project

        key = (path, stamp(path))
        project = self._loaded.pop(key, None) or Project.load(path, limits=self.limits)
        self._loaded[key] = project
        while len(self._loaded) > self.LOADED:
            self._loaded.popitem(last=False)
        return key, project

    def details(self, folder, relative):
        from ...pages import page_list, summary

        with self._lock:
            path = resolve(folder, relative)
            project = self._load(path)[1]
            pages = summary(project)
            layers = sum(page["layers"] for page in pages["pages"]) if pages else len(project.state["layers"])
            canvas = project.state["canvas"]
            return {
                "path": relative, "name": path.stem, "width": canvas["width"], "height": canvas["height"],
                "layers": layers, "pages": [page["name"] for page in page_list(project)],
                "formats": [{"format": key, "title": title} for key, title in FORMATS.items()
                            if key != "pptx" or pages],
            }

    def preview(self, folder, relative, page=None, width=480):
        """A PNG of one page (the first unless ``page`` says which), at most ``width`` pixels on its longer side."""
        from PIL import Image

        width = max(16, min(MAX_WIDTH, width))
        with self._lock:
            path = resolve(folder, relative)
            key, project = self._load(path)
            page = page or (1 if project.state.get("pages") else None)
            wanted = (*key, page, width)
            data = self._previews.pop(wanted, None)
            if data is None:
                image = project.render(page=page)
                image.thumbnail((width, width), Image.Resampling.LANCZOS)
                stream = io.BytesIO()
                image.save(stream, "PNG", compress_level=3)
                data = stream.getvalue()
            self._previews[wanted] = data
            while len(self._previews) > self.PREVIEWS:
                self._previews.popitem(last=False)
            return data

    def save_copy(self, folder, relative, kind, page=None):
        """Export the document beside itself. A PNG or SVG holds one page; a PDF or PowerPoint file holds all."""
        from ...errors import require

        require(kind in FORMATS, "Choose one of the listed file types", "invalid_input", field="format")
        with self._lock:
            path = resolve(folder, relative)
            project = self._load(path)[1]
            paged = bool(project.state.get("pages"))
            single = paged and kind in ("png", "svg")
            suffix = f"-page-{page or 1}" if single else ""
            target = free_name(path.with_name(f"{path.stem}{suffix}.{kind}"))
            project.export(target, **({"page": page or 1} if single else {}))
        return {"saved": target.relative_to(Path(folder).resolve()).as_posix()}
