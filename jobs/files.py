import json


def canonical_json(value: dict) -> str:
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))
