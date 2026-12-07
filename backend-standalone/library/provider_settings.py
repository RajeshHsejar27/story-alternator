"""Local provider credentials; never returned by the provider registry."""
import json
import os
from pathlib import Path

FILE = "provider-settings.json"

def read(root):
    path = Path(root) / FILE
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))

def save(root, provider, api_key=None, model=None, remove_key=False):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = read(root)
    entry = data.get(provider, {})
    if api_key is not None:
        entry["api_key"] = api_key
    if remove_key:
        entry.pop("api_key", None)
    if model is not None:
        entry["model"] = model
    data[provider] = entry
    target = root / FILE
    temporary = root / (FILE + ".tmp")
    fd = os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        os.chmod(target, 0o600)
    finally:
        temporary.unlink(missing_ok=True)
