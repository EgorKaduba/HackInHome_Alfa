from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import llm, assistant
from .analysis import analyze
from .strategies import generate, evaluate_all, local_reviews, generate_from_reviews
from .model import DATA, ROOT, compare, empty, read_json

BUILD = "groq-decision-r11"
app = FastAPI(title="AI Process Architect", version="2.1")

def decision_routes():
    paths = {r.path for r in app.routes if "POST" in (getattr(r, "methods", None) or ())}
    return {"chat": "/api/assistant/chat" in paths, "roadmap": "/api/assistant/roadmap" in paths}


@app.get("/api/config")
def config():
    base, model = llm.config()
    provider = "Groq" if base == llm.GROQ_BASE else urlsplit(base).hostname or ""
    return {"app": "ai-process-architect", "build": BUILD, "features": decision_routes(), "llm": llm.configured(), "model": model, "provider": provider,
            "examples": [read_json(p) for p in sorted((DATA/"processes").glob("*.json"))],
            "fixture": read_json(DATA/"scenario_P001_to_be.json")}


@app.post("/api/evaluate")
def evaluate(payload: dict = Body(...)):
    try:
        process = payload["process"]
        scenario = payload["scenario"] if "scenario" in payload else empty(process)
        return compare(process, scenario)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise HTTPException(422, f"Ошибка данных: {exc}") from exc


@app.post("/api/analyze")
def analysis(payload: dict = Body(...)):
    started = perf_counter()
    result = evaluate(payload)
    process = payload["process"]
    rows = analyze(process)
    if payload.get("prepare_strategies") is False and payload.get("use_llm") is not True:
        return {"result": result, "recommendations": rows, "strategy_reviews": {}, "strategies": [],
                "mode": "Локальные правила", "note": "", "cache_status": "off",
                "elapsed_ms": round((perf_counter() - started) * 1000, 1)}
    reviews = local_reviews(rows)
    mode, note, cache_status = "Локальные правила", "", "off"
    if payload.get("use_llm") is True:
        try:
            reviews, cache_status = llm.assisted(process, rows)
            if cache_status != "skipped":
                mode = "LLM · " + llm.config()[1]
        except TimeoutError:
            note = "Лимит ожидания LLM (9 с) исчерпан. Показаны локальные рекомендации."
        except HTTPError as exc:
            if exc.code == 429:
                note = "Провайдер временно ограничил частоту запросов. Показаны локальные рекомендации. Повторите анализ позже."
            elif exc.code == 400:
                note = "Groq отклонил запрос (HTTP 400). Показаны локальные рекомендации. Для уточнения запустите diagnose_groq.py."
            elif exc.code in (401, 403):
                note = f"Провайдер отклонил доступ (HTTP {exc.code}). Проверьте ключ и доступность API. Показаны локальные рекомендации."
            else:
                note = f"Провайдер вернул HTTP {exc.code}. Показаны рекомендации локальных правил."
        except (URLError, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
            note = "LLM недоступна или её ответ не прошёл проверку. Показаны рекомендации локальных правил."
    current = payload.get("scenario", empty(process))
    return {"result": result, "recommendations": reviews["balanced"], "strategy_reviews": reviews,
            "strategies": generate_from_reviews(process, reviews, current), "mode": mode, "note": note,
            "cache_status": "fallback" if note else cache_status,
            "elapsed_ms": round((perf_counter() - started) * 1000, 1)}


@app.post("/api/strategies")
def strategies(payload: dict = Body(...)):
    try:
        return generate(payload["process"], payload["recommended"], payload["current"])
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise HTTPException(422, f"Ошибка сценария: {exc}") from exc


@app.post("/api/strategies/evaluate")
def strategies_evaluate(payload: dict = Body(...)):
    try:
        return evaluate_all(payload["process"], payload["scenarios"], payload["context"])
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise HTTPException(422, f"Ошибка сценария: {exc}") from exc


@app.post("/api/assistant/chat")
def assistant_chat(payload: dict = Body(...)):
    try:
        return assistant.chat(payload)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise HTTPException(422, f"Ошибка запроса: {exc}") from exc


@app.post("/api/assistant/roadmap")
def assistant_roadmap(payload: dict = Body(...)):
    try:
        return assistant.roadmap(payload)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise HTTPException(422, f"Ошибка сценария: {exc}") from exc


@app.get("/")
def index():
    return FileResponse(ROOT/"frontend/dist/index.html", headers={"Cache-Control": "no-store"})


app.mount("/assets", StaticFiles(directory=ROOT/"frontend/dist/assets", check_dir=False), name="assets")
