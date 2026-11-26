"""What `check` holds a construct's claims to: the evidence saved in its project (docs/PROVENANCE.md).

Evidence is acquired by tools; the agent only points at it. `construct fetch` saves pictures and page snapshots and
writes their entries (fetch.py); here `check` notices an entry the tool did not write. Every finding is a warning,
and only with the scene's folder (`base`): the scene alone cannot say what was saved.
"""

import hashlib
import json
from pathlib import Path


def dossiers(base):
    """The dossier folders a construct reads: beside its scene, or one or two folders up (a world's member), the
    same places the face check looks (audit.saved_photos)."""
    if base is None:
        return []
    base = Path(base)
    seen, out = set(), []
    for d in (base, base.parent, base.parent.parent):
        p = d / "dossier"
        if p.is_dir() and p.resolve() not in seen:
            seen.add(p.resolve())
            out.append(p)
    return out


def _entries(path):
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    except (OSError, ValueError):
        return []
    return [e for e in doc if isinstance(e, dict)] if isinstance(doc, list) else []


def _file_of(listing, entry):
    """The file an entry names, inside its dossier; None when it names none or one outside it."""
    name = str(entry.get("file") or "")
    if not name:
        return None
    folder = listing.parent
    path = (folder.parent / name) if name.startswith(folder.name + "/") else (folder / name)
    try:
        if not path.resolve().is_relative_to(folder.parent.resolve()):
            return None
    except OSError:
        return None
    return path


def _sha(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def credit_problems(base):
    """(code, file, message) for each entry in dossier/photos/credits.json or dossier/pages/index.json that the fetch
    tool did not write (no fetched_at or sha256: `credit-unfetched`), or whose saved file no longer matches the hash
    it recorded (`credit-altered`). A file that is gone is not judged here (the board keeps credits whose pictures
    were removed; the face check asks for the picture)."""
    out = []
    for d in dossiers(base):
        for listing, hashed in ((d / "photos" / "credits.json", "sha256"), (d / "pages" / "index.json", "snapshot_sha256")):
            where = "%s/%s" % (listing.parent.name, listing.name)
            for e in _entries(listing):
                name = str(e.get("file") or "?")
                if not e.get("fetched_at") or not e.get("sha256") or (hashed != "sha256" and not e.get(hashed)):
                    out.append(("credit-unfetched", name,
                                "%s: its entry in %s was not written by construct fetch (no fetched_at or sha256): "
                                "what it records was typed, not acquired" % (name, where)))
                    continue
                path = _file_of(listing, e)
                if path is None or not path.is_file():
                    continue
                digest = _sha(path)
                if digest is not None and digest != e.get(hashed):
                    out.append(("credit-altered", name,
                                "%s: the file no longer matches the sha256 construct fetch recorded in %s: it was "
                                "changed after it was fetched" % (name, where)))
    return out
