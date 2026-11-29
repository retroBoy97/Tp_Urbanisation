"""
Generates the files in contracts/ from the Python models.
Run it after any change to common/models.py:  python services/export_contracts.py
"""
import json
from pathlib import Path

from common.models import LivraisonConfirmee

CONTRACTS = Path(__file__).resolve().parent.parent / "contracts"


def event_schema(model) -> dict:
    """Build a clean JSON Schema for an event model.

    Args:
        model (type[BaseModel]): the Pydantic event class, e.g. LivraisonConfirmee

    Returns:
        dict: the schema, with $schema header and every field required
    """
    schema = model.model_json_schema()
    for prop in schema["properties"].values():
        prop.pop("title", None)
        prop.pop("default", None)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": schema["title"],
        "description": schema["description"],
        "type": "object",
        "properties": schema["properties"],
        "required": list(schema["properties"]),
    }


def write(name: str, content: dict) -> None:
    """Save a contract file into contracts/.

    Args:
        name (str): file name, e.g. "livraison-confirmee.json"
        content (dict): the content to write as formatted JSON
    """
    path = CONTRACTS / name
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
    print(f"written {path.relative_to(CONTRACTS.parent)}")


if __name__ == "__main__":
    write("livraison-confirmee.json", event_schema(LivraisonConfirmee))
