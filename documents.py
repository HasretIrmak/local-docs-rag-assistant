"""The document library: which files can be chatted with, and storing uploads."""
import os
import re
from pathlib import Path
from typing import BinaryIO, Dict, List, Optional

from config import DEMO_DIR, MAX_UPLOAD_MB, SCAN_LOCAL_FOLDERS, UPLOAD_DIR
from embeddings import file_hash
from preprocessing import SUPPORTED_EXTENSIONS, DocumentError

# Dependency folders hold no user documents but can make a scan take minutes.
SKIPPED_DIRS = {"node_modules", "__pycache__", "venv", "env", "site-packages"}


def document_folders() -> List[Path]:
    folders = [UPLOAD_DIR, DEMO_DIR]
    if SCAN_LOCAL_FOLDERS:
        folders += [Path.home() / name for name in ("Desktop", "Documents", "Downloads")]
    return folders


def list_documents() -> List[Dict[str, str]]:
    found = {}
    for folder in document_folders():
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIPPED_DIRS]
            for name in files:
                if Path(name).suffix.lower() in SUPPORTED_EXTENSIONS and not name.startswith((".", "~$")):
                    path = (Path(root) / name).resolve()
                    found[path] = {"name": name, "path": str(path), "folder": path.parent.name}
    return sorted(found.values(), key=lambda d: d["name"].lower())


def find_document(path: Optional[str] = None, name: Optional[str] = None) -> Optional[Path]:
    """Resolve a document, but only if it is in the library (never an arbitrary path)."""
    for document in list_documents():
        if (path and document["path"] == path) or (not path and document["name"] == name):
            return Path(document["path"])
    return None


def save_upload(filename: str, stream: BinaryIO) -> Path:
    """Store an upload under a safe, unique name. The same file is not stored twice."""
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", re.split(r"[\\/]", filename)[-1]).strip(" .")
    suffix = Path(name).suffix.lower()
    stem = Path(name).stem[:120]
    if suffix not in SUPPORTED_EXTENSIONS or not stem:
        raise DocumentError("Yalnızca PDF, DOCX ve PPTX dosyaları yüklenebilir.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    partial = UPLOAD_DIR / f".{os.urandom(8).hex()}.part"
    try:
        size = 0
        with open(partial, "wb") as out:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise DocumentError(f"Dosya çok büyük (en fazla {MAX_UPLOAD_MB} MB).")
                out.write(block)
        if size == 0:
            raise DocumentError("Dosya boş.")

        target = UPLOAD_DIR / f"{stem}{suffix}"
        number = 2
        while target.exists():
            if file_hash(target) == file_hash(partial):
                return target
            target = UPLOAD_DIR / f"{stem} ({number}){suffix}"
            number += 1
        partial.rename(target)
        return target
    finally:
        partial.unlink(missing_ok=True)
