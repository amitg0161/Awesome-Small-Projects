"""Small dependency-free vector memory for within-run agent context retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any


_VECTOR_SIZE = 128


def _vectorize(text: str) -> list[float]:
    vector = [0.0] * _VECTOR_SIZE
    for token in re.findall(r"[a-z0-9]+", text.casefold()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest()
        index = int.from_bytes(digest, "big") % _VECTOR_SIZE
        vector[index] += 1.0
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude:
        vector = [value / magnitude for value in vector]
    return vector


def index_context(agent: str, content: dict[str, Any]) -> dict[str, Any]:
    """Create a JSON-serializable memory entry with a normalized token vector."""
    text = "{} {}".format(agent, json.dumps(content, sort_keys=True, ensure_ascii=True))
    return {
        "agent": agent,
        "text": text,
        "content": content,
        "vector": _vectorize(text),
    }


def retrieve_context(
    entries: list[dict[str, Any]], agent: str, query: str
) -> dict[str, Any]:
    """Retrieve the closest indexed context for an agent using cosine similarity."""
    query_vector = _vectorize(query)
    candidates = [entry for entry in entries if entry["agent"] == agent]
    if not candidates:
        raise RuntimeError("No indexed context is available for {}.".format(agent))

    match = max(
        candidates,
        key=lambda entry: sum(
            query_value * stored_value
            for query_value, stored_value in zip(query_vector, entry["vector"])
        ),
    )
    score = sum(
        query_value * stored_value
        for query_value, stored_value in zip(query_vector, match["vector"])
    )
    return {"agent": agent, "content": match["content"], "similarity": score}
