from math import fsum
from typing import TypeGuard

from config.feature_flags import FeatureFlags


def _is_number(value: object) -> TypeGuard[int | float]:
    """Acceptăm doar int și float, excluzând bool."""
    return type(value) in (int, float)


def _validate_config(config: dict) -> None:
    if not isinstance(config, dict):
        raise ValueError("config trebuie să fie un dicționar.")

    alpha = config.get("alpha")
    if not _is_number(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha trebuie să fie strict între 0 și 1.")

    bonus_weight = config.get("bonus_weight")
    if not _is_number(bonus_weight) or not 0 <= bonus_weight <= 1:
        raise ValueError("bonus_weight trebuie să fie în intervalul [0, 1].")

    weights = config.get("status_weights")
    if not isinstance(weights, dict) or not weights:
        raise ValueError("status_weights trebuie să fie un dicționar nevid.")
    for status, weight in weights.items():
        if not isinstance(status, str) or not status.strip():
            raise ValueError("Numele statusului trebuie să fie un string nevid.")
        if not _is_number(weight) or not 0 <= weight <= 1:
            raise ValueError(f"Ponderea pentru {status} trebuie să fie în [0, 1].")


def _validate_origin(origin: dict, status_weights: dict) -> None:
    if not isinstance(origin, dict):
        raise ValueError("Fiecare origine trebuie să fie un dicționar.")

    source = origin.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source trebuie să fie o cale nevidă.")

    distance = origin.get("distance")
    if type(distance) is not int or distance < 0:
        raise ValueError("distance trebuie să fie un întreg nenegativ.")

    order = origin.get("order")
    if type(order) is not int or order < 1:
        raise ValueError("order trebuie să fie un întreg pozitiv.")

    status = origin.get("status")
    if not isinstance(status, str) or status not in status_weights:
        raise ValueError(f"status necunoscut sau lipsă: {status!r}.")


def calculate_execution_relevance(
    origins: list[dict], config: dict, flags: FeatureFlags = FeatureFlags()
) -> dict:
    """Calculează scorul brut H pentru un fișier dintr-un singur job.

    Fiecare comandă contribuie o singură dată. La egalitate păstrăm
    prima origine întâlnită. Scorul poate ajunge la 1 + bonus_weight.
    """
    # A4.2 — Validăm datele înainte de a calcula contribuțiile.
    _validate_config(config)
    if not isinstance(origins, list):
        raise ValueError("origins trebuie să fie o listă.")
    weights = config["status_weights"]
    for origin in origins:
        _validate_origin(origin, weights)

    contributions_by_command = {}
    for origin in origins:
        # A4.3 — La distanța 0 contribuția este chiar ponderea statusului.
        status_weight = weights[origin["status"]] if flags.use_status else 1.0
        decay = config["alpha"] ** origin["distance"] if flags.use_distance else 1.0
        contribution = status_weight * decay

        # A4.4 — Mai multe trasee din aceeași comandă nu aduc bonus.
        order = origin["order"]
        previous = contributions_by_command.get(order)
        if previous is None or contribution > previous["contribution"]:
            contributions_by_command[order] = {
                **origin,
                "status_weight": status_weight,
                "decay": decay,
                "contribution": contribution,
            }

    # A4.5 — Eliminăm o singură apariție a maximului, chiar și la egalitate.
    contributions = list(contributions_by_command.values())
    values = [item["contribution"] for item in contributions]
    maximum = max(values, default=0.0)
    if values:
        values.remove(maximum)
    remaining_sum = fsum(values)
    capped_remaining = min(remaining_sum, maximum)
    bonus = config["bonus_weight"] * capped_remaining if flags.use_multiple_origins_bonus else 0.0

    # A4.6 — Păstrăm valorile intermediare pentru explicarea scorului.
    return {
        "score": maximum + bonus,
        "maximum": maximum,
        "remaining_sum": remaining_sum,
        "capped_remaining": capped_remaining,
        "bonus": bonus,
        "contributions": contributions,
    }


def calculate_relevance(
    dependencies: dict, config: dict, flags: FeatureFlags = FeatureFlags()
) -> dict[str, dict]:
    """A4. Sortează rezultatul A3 descrescător după scorul brut de execuție.

    config este secțiunea execution_relevance din rules.json.
    La scoruri egale păstrăm ordinea descoperirii din A3.
    """
    if not flags.execution_relevance:
        return {}

    results = {}
    for path, info in dependencies.items():
        # Folosim toate originile, inclusiv cele din comenzi diferite.
        relevance = calculate_execution_relevance(info["origins"], config, flags)
        results[path] = {**info, **relevance}

    return dict(sorted(results.items(), key=lambda item: item[1]["score"], reverse=True))
