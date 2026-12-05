"""Schema, topology and economics of a linear process. All times are per case."""
from copy import deepcopy
from math import isfinite
import json
from pathlib import Path

import networkx as nx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


PROCESS = Draft202012Validator(read_json(DATA / "process.schema.json"))
SCENARIO = Draft202012Validator(read_json(DATA / "to_be.schema.json"))


def validate(value, validator):
    error = next(validator.iter_errors(value), None)
    if error is None:
        return
    where = ".".join(map(str, error.absolute_path)) or "JSON"
    messages = {
        "type": f"неверный тип, требуется {error.validator_value}",
        "minimum": f"значение должно быть ≥ {error.validator_value}",
        "maximum": f"значение должно быть ≤ {error.validator_value}",
        "enum": f"допустимые значения: {error.validator_value}",
        "not": "для одного времени укажите минуты или множитель",
        "minLength": "требуется непустая строка",
        "minItems": "требуется хотя бы один этап",
        "maxItems": "допустимо до 30 этапов",
        "uniqueItems": "обнаружены дубликаты",
        "additionalProperties": "объект содержит неизвестное поле",
    }
    message = messages.get(error.validator, error.message)
    if error.validator == "required":
        missing = [k for k in error.validator_value if k not in error.instance]
        message = "отсутствует поле " + ", ".join(missing)
    raise ValueError(f"{where} — {message}")


def graph(process):
    validate(process, PROCESS)
    steps = process["steps"]
    ids = [s["step_id"] for s in steps]
    if len(set(ids)) != len(ids):
        raise ValueError("step_id должны быть уникальными")
    network = nx.DiGraph()
    network.add_nodes_from(ids)
    for i, step in enumerate(steps):
        if step["next_steps"] != ids[i+1:i+2]:
            raise ValueError(f'{step["step_id"]}.next_steps — ожидается {ids[i+1:i+2]}, получено {step["next_steps"]}')
        network.add_edges_from((step["step_id"], target) for target in step["next_steps"])
    return [{"source": a, "target": b} for a, b in network.edges]


def empty(process):
    return {"scenario_id": "local", "process_id": process["process_id"],
            "name": "Рабочий сценарий", "step_overrides": []}


def metrics(steps, volume, rate):
    active = sum(s["processing_min"] for s in steps)
    waiting = sum(s["waiting_min"] for s in steps)
    hours = volume * active / 60
    result = dict(active_minutes=active, waiting_minutes=waiting, cycle_minutes=active+waiting,
                  monthly_labor_hours=hours, monthly_labor_cost_rub=hours*rate)
    if not all(isfinite(x) for x in result.values()):
        raise ValueError("Значения превышают точность калькулятора")
    return result


def compare(process, scenario):
    edges = graph(process)
    validate(scenario, SCENARIO)
    if scenario["process_id"] != process["process_id"]:
        raise ValueError("process_id сценария отличается от исходного процесса")
    steps = deepcopy(process["steps"])
    by_id = {s["step_id"]: s for s in steps}
    seen = set()
    for change in scenario["step_overrides"]:
        key = change["step_id"]
        if key not in by_id or key in seen:
            raise ValueError(f"step_id «{key}» неизвестен или указан дважды")
        seen.add(key)
        step = by_id[key]
        active = step["processing_min"]
        for kind in ("processing", "waiting"):
            minutes, factor = kind+"_min", kind+"_factor"
            if minutes in change or factor in change:
                if not change[kind+"_assumption"].strip():
                    raise ValueError(f"{key}: объясните изменение {minutes}")
                step[minutes] = change[minutes] if minutes in change else step[minutes]*change[factor]
        tech = change["technology"]
        automatic = tech not in {"manual", "none"}
        if step["automation_policy"] == "manual_only" and (automatic or step["processing_min"] < active):
            raise ValueError(f"{key}: manual_only требует ручного выполнения без сокращения активного времени")
        review = (automatic and step["automation_policy"] == "human_review") or tech == "ocr_llm_human_review"
        if review and not change.get("human_control", "").strip():
            raise ValueError(f"{key}: укажите human_control — кто и как подтверждает результат")
    context = {k: process[k] for k in ("monthly_volume", "hourly_cost_rub")}
    context.update(scenario.get("comparison_context", {}))
    a, b = [metrics(x, context["monthly_volume"], context["hourly_cost_rub"]) for x in (process["steps"], steps)]
    delta = {k: a[k]-b[k] for k in a}
    for k in ("active_minutes", "cycle_minutes"):
        delta[k+"_pct"] = delta[k]/a[k]*100 if a[k] else None
    return dict(edges=edges, steps=steps, context=context, before=a, after=b, delta=delta)
