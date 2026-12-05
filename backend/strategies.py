"""Independent strategy hypotheses; all KPI calculations use the existing calculator."""
from copy import deepcopy
from .model import compare, empty

NAMES = {
    "conservative": "Консервативный",
    "balanced": "Сбалансированный",
    "maximum": "Максимальная автоматизация",
    "custom": "Пользовательский",
}
PRESETS = tuple(k for k in NAMES if k != "custom")
SIMPLE = {"manual", "none", "rules_api", "template_automation"}


def local_reviews(rows):
    """Honest fallback: no amplified numbers or unsupported new technologies."""
    balanced = deepcopy(rows)
    conservative = deepcopy(rows)
    for row in conservative:
        o = row["override"]
        if o["technology"] not in SIMPLE:
            row["override"] = {"step_id": o["step_id"], "technology": "none",
                               "rationale": "Простого варианта автоматизации по имеющимся данным нет; сохранить этап."}
            row["risk"] = "Для другого подхода необходимы дополнительные сведения."
        else:
            for k in ("waiting_min", "waiting_factor", "waiting_assumption"):
                o.pop(k, None)
    return {"conservative": conservative, "balanced": balanced, "maximum": deepcopy(balanced)}


def generate_from_reviews(process, reviews, current):
    context = compare(process, current)["context"]
    if set(reviews) != set(PRESETS):
        raise ValueError("Нужны три стратегии")
    ids = [s["step_id"] for s in process["steps"]]
    result = []
    for key in PRESETS:
        overrides = [deepcopy(r["override"]) for r in reviews[key]]
        if [o["step_id"] for o in overrides] != ids:
            raise ValueError("Стратегия должна охватывать исходные этапы по порядку")
        scenario = {**empty(process), "scenario_id": key, "name": NAMES[key],
                    "comparison_context": deepcopy(context), "step_overrides": overrides}
        compare(process, scenario)
        result.append(scenario)
    result.append({**deepcopy(current), "scenario_id": "custom", "name": NAMES["custom"],
                   "comparison_context": deepcopy(context)})
    return result


def generate(process, recommended, current):
    # Legacy/local endpoint: never present calculated multipliers as distinct AI strategies.
    compare(process, {**empty(process), "step_overrides": recommended})
    by_id = {o["step_id"]: o for o in recommended}
    rows = [{"override": by_id.get(s["step_id"], {
        "step_id": s["step_id"], "technology": "manual" if s["automation_policy"] == "manual_only" else "none",
        "rationale": "Сохранить этап."}), "source": "rules", "risk": "Проверить допущения на пилоте."} for s in process["steps"]]
    return generate_from_reviews(process, local_reviews(rows), current)


def evaluate_all(process, scenarios, context):
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= len(NAMES):
        raise ValueError("Укажите от 1 до 4 сценариев")
    if not isinstance(context, dict) or set(context) != {"monthly_volume", "hourly_cost_rub"}:
        raise ValueError("Укажите общий объём и ставку для сравнения")
    ids = set()
    results = []
    for scenario in scenarios:
        key = scenario["scenario_id"]
        if key not in NAMES or key in ids:
            raise ValueError("Неизвестный или повторный идентификатор стратегии")
        ids.add(key)
        checked = {**scenario, "comparison_context": deepcopy(context)}
        results.append({"scenario_id": key, "result": compare(process, checked)})
    return results
