"""Build the consumer variant of the result schema.

The producer schema is strict (additionalProperties: false) so the service cannot emit an
unplanned field. Consumers (UI, block 3, the QA post-processor) validate against this
variant instead: the same rules, but unknown properties are allowed, so a minor schema
version that only adds fields does not break them.

    python scripts/make_consumer_schema.py      # rewrites schemas/consumer/...
"""
import copy
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "schemas/photo-analysis-result.schema.json"
DST = ROOT / "schemas/consumer/photo-analysis-result.consumer.schema.json"


def _open(node):
    if isinstance(node, dict):
        if node.get("additionalProperties") is False:
            del node["additionalProperties"]
        for value in node.values():
            _open(value)
    elif isinstance(node, list):
        for value in node:
            _open(value)


def consumer_schema(schema: dict) -> dict:
    out = copy.deepcopy(schema)
    _open(out)
    out["$id"] = out["$id"].replace("/result.schema.json", "/consumer/result.schema.json")
    out["title"] = "PhotoAnalysisResult (consumer)"
    out["description"] = out["description"] + " Consumer variant: unknown properties are allowed."
    return out


if __name__ == "__main__":
    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_text(json.dumps(consumer_schema(json.loads(SRC.read_text(encoding="utf-8"))), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(DST)
