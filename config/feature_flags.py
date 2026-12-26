import json
from dataclasses import dataclass
from pathlib import Path


FLAGS_PATH = Path(__file__).with_suffix(".json")


@dataclass(frozen=True)
class FeatureFlags:
    execution_relevance: bool = True
    use_distance: bool = True
    use_status: bool = True
    use_multiple_origins_bonus: bool = True
    missing_information: bool = False
    use_declaration_detection: bool = True
    use_usage_detection: bool = True
    use_inconsistency_detection: bool = True


def parse_feature_flags(data: dict) -> FeatureFlags:
    """Respingem opțiunile lipsă sau scrise greșit pentru a evita experimente ambigue."""
    sections = {
        "strategies": {"execution_relevance"},
        "execution": {"use_distance", "use_status", "use_multiple_origins_bonus"},
    }
    if isinstance(data, dict) and "missing_information" in data:
        sections["strategies"].add("missing_information")
        sections["missing_information"] = {
            "use_declaration_detection", "use_usage_detection", "use_inconsistency_detection"
        }
    if not isinstance(data, dict) or set(data) != set(sections):
        raise ValueError("Secțiuni invalide în feature_flags.json.")

    for section, keys in sections.items():
        values = data[section]
        if not isinstance(values, dict) or set(values) != keys:
            raise ValueError(f"{section} trebuie să conțină exact: {', '.join(sorted(keys))}.")
        for key, value in values.items():
            if not isinstance(value, bool):
                raise ValueError(f"{section}.{key} trebuie să fie true sau false.")

    return FeatureFlags(**data["strategies"], **data["execution"], **data.get("missing_information", {}))


def load_feature_flags(path: Path = FLAGS_PATH) -> FeatureFlags:
    return parse_feature_flags(json.loads(path.read_text(encoding="utf-8-sig")))
