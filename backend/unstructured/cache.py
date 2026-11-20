"""Extraction cache (Developer A, task 6): never pay twice for the same image, prompt and model.

Key = sha256(image) + prompt_version + model. A changed image, prompt or model is a new key, so it is re-read
deliberately; anything else is served from output/unstructured/cache/ (git-ignored — answers hold personal data).
Only successful answers are cached, so failed reads are retried on the next run.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional


def cache_key(image_sha256: str, prompt_version: str, model: str) -> str:
    """Cache key for one image reading. The same image, prompt version and model always give the same key, so each image
    is paid for only once."""
    return hashlib.sha256(f"{image_sha256}|{prompt_version}|{model}".encode("utf-8")).hexdigest()[:32]


class ExtractionCache:
    """Saved model answers, one JSON file per image reading, so re-runs cost nothing."""
    def __init__(self, directory: Path):
        """Keep the cache in `directory` (created on the first save)."""
        self.directory = directory

    def _path(self, key: str) -> Path:
        """The file that holds the answer for this key."""
        return self.directory / f"{key}.json"

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        """Return the saved answer for this key, or None if there is none. A damaged file also counts as none."""
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return None  # a damaged cache file is treated as a miss and overwritten

    def put(self, key: str, value: Dict[str, Any]) -> None:
        """Save an answer for this key. Written to a temp file and then swapped in, so a crash never leaves half a file.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self._path(key).with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._path(key))
