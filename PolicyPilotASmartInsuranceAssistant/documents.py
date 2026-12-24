import json
from pathlib import Path


class DocumentError(RuntimeError):
    pass


def load_document(path):
    if not path:
        return None
    file_path = Path(path)
    if not file_path.exists():
        raise DocumentError("Document file not found: {}".format(file_path))
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DocumentError("Invalid JSON document {}: {}".format(file_path, exc))
        return {"format": "json", "path": str(file_path), "content": data}
    if suffix in {".txt", ".text"}:
        content = file_path.read_text(encoding="utf-8")
        fields = {}
        for line in content.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key.strip()] = value.strip()
        return {"format": "text", "path": str(file_path), "content": content, "fields": fields}
    raise DocumentError("Unsupported document type '{}'; use .txt or .json.".format(suffix))
