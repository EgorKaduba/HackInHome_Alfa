import copy
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import perf_counter

from fastapi import HTTPException
from backend import llm
from backend.app import analysis, evaluate
from backend.analysis import analyze
from backend.model import DATA, ROOT, compare, empty, read_json


def strategy_reply(steps):
    """Complete test response with independent technology choices; no live API."""
    answers=[]
    for step in steps:
        sid=step["step_id"]
        def decision(tech, active=None, waiting=None):
            return dict(technology=tech, rationale="Пилот по данным этапа", risk="Проверить качество на пилоте.",
                human_control="Специалист сверяет результат" if tech not in {"manual", "none"} else "",
                processing_min=step["processing_min"] if active is None else active,
                waiting_min=step["waiting_min"] if waiting is None else waiting,
                processing_assumption="Устранить ручной ввод, измерить время проверки" if active is not None else "",
                waiting_assumption="Выделить окно обработки, измерить очередь" if waiting is not None else "")
        active=step["processing_min"]
        a=decision("rules_api",active*.9)
        b=decision("ocr_llm_human_review" if step["action_type"]=="document_analysis" else "rules_api",active*.7)
        c=decision("llm_assistant" if step["action_type"]=="document_analysis" else "rules_api",active*.6)
        answers.extend(dict(step_id=sid,strategy=key,**value) for key,value in (("conservative",a),("balanced",b),("maximum",c)))
    return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"decisions":answers})}}]}


class Acceptance(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"GROQ_API_KEY": "unit-test-only"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        fresh_cache = patch.object(llm, "cache", llm.ReviewCache())
        fresh_cache.start()
        self.addCleanup(fresh_cache.stop)
        self.p, self.p2, self.p3 = [read_json(p) for p in sorted((DATA/"processes").glob("*.json"))]
        self.sc = read_json(DATA/"scenario_P001_to_be.json")
        self.ref = read_json(ROOT/"tests/expected_public_metrics.json")

    def asis(self, p):
        return compare(p, empty(p))

    def changes(self, *rows):
        return {**empty(self.p), "step_overrides": list(rows)}

    def numbers(self, actual, expected):
        for k, v in expected.items():
            self.assertAlmostEqual(actual[k], v, delta=.01, msg=k)

    def test_P01_graph(self):
        self.assertEqual(len(self.asis(self.p)["edges"]), 5)
        self.assertEqual(len(self.p["steps"]), 6)

    def test_P02_baseline(self):
        self.numbers(self.asis(self.p)["before"], self.ref["P001_as_is"])

    def test_P03_fixture(self):
        r = compare(self.p, self.sc)
        self.numbers(r["after"], self.ref["P001_to_be"])
        keys = ["active_minutes", "cycle_minutes", "monthly_labor_hours", "monthly_labor_cost_rub", "active_minutes_pct", "cycle_minutes_pct"]
        expected_names = ["active_saved_per_case_min", "cycle_saved_per_case_min", "monthly_labor_hours_saved", "gross_labor_saving_rub_per_month", "active_reduction_percent", "cycle_reduction_percent"]
        self.numbers(r["delta"], {k:self.ref["P001_delta"][n] for k,n in zip(keys,expected_names)})
        for a,b in zip(self.p["steps"],r["steps"]):
            self.assertEqual(a["next_steps"], b["next_steps"])
            self.assertEqual(a["step_id"], b["step_id"])

    def check_context(self,key,value,cost,hours):
        base = compare(self.p,self.sc)
        r = compare(self.p,{**self.sc,"comparison_context":{key:value}})
        for side in ("before","after"):
            self.assertAlmostEqual(r[side]["monthly_labor_cost_rub"], base[side]["monthly_labor_cost_rub"]*cost)
            self.assertAlmostEqual(r[side]["monthly_labor_hours"], base[side]["monthly_labor_hours"]*hours)
            self.assertEqual(r[side]["cycle_minutes"],base[side]["cycle_minutes"])

    def test_P04_volume(self):
        self.check_context("monthly_volume",2000,2,2)

    def test_P05_rate(self):
        self.check_context("hourly_cost_rub",1500,1.25,1)

    def test_P06_invalid_schema(self):
        self.p["steps"][0]["processing_min"]=-1
        with self.assertRaisesRegex(ValueError,"processing_min"):
            self.asis(self.p)

    def test_P07_invalid_edge(self):
        self.p["steps"][0]["next_steps"]=["X"]
        with self.assertRaisesRegex(ValueError,"next_steps"):
            self.asis(self.p)

    def test_P08_second_process(self):
        self.numbers(self.asis(self.p2)["before"],self.ref["P002_as_is"])

    def test_P09_optimized(self):
        rows=analyze(self.p3)
        self.assertFalse(any(row["signals"] for row in rows))
        r=compare(self.p3,{**empty(self.p3),"step_overrides":[row["override"] for row in rows]})
        self.assertEqual(r["before"],r["after"])
        self.numbers(r["after"],self.ref["P003_as_is"])

    def test_P10_manual_only(self):
        for updates in ({"technology":"rules_api"},{"processing_min":0}):
            row={**self.sc["step_overrides"][4],**updates}
            with self.assertRaisesRegex(ValueError,"manual_only"):
                compare(self.p,self.changes(row))

    def test_P11_conflict(self):
        row={**self.sc["step_overrides"][0],"processing_factor":.5}
        with self.assertRaises(ValueError):
            compare(self.p,self.changes(row))

    def test_P12_idempotent(self):
        row=self.sc["step_overrides"][1]
        del row["processing_min"]
        row["processing_factor"]=.5
        for _ in range(2):
            self.assertEqual(compare(self.p,self.sc)["steps"][1]["processing_min"],9)

    def test_P13_bad_ids(self):
        o=self.sc["step_overrides"][0]
        for scenario in (self.changes(o,o),self.changes({**o,"step_id":"X"}),{**self.sc,"process_id":"unknown"}):
            with self.assertRaises(ValueError):
                compare(self.p,scenario)

    def test_P14_human_review(self):
        del self.sc["step_overrides"][1]["human_control"]
        with self.assertRaisesRegex(ValueError,"human_control"):
            compare(self.p,self.sc)
        self.assertIn("сверяет",analyze(self.p)[1]["override"]["human_control"])

    def test_P15_waiting_assumption(self):
        del self.sc["step_overrides"][4]["waiting_assumption"]
        with self.assertRaisesRegex(ValueError,"waiting_assumption"):
            compare(self.p,self.sc)

    def test_P16_reset(self):
        original=copy.deepcopy(self.p)
        compare(self.p,self.sc)
        r=self.asis(self.p)
        self.assertEqual(r["before"],r["after"])
        self.assertEqual(self.p,original)

    def test_new_process_and_zero_baseline(self):
        self.p["steps"]=self.p["steps"][:1]
        step=self.p["steps"][0]
        step.update(step_id="узел-73",processing_min=0,waiting_min=0,next_steps=[])
        self.p["process_id"]="U-99"
        r=self.asis(self.p)
        self.assertIsNone(r["delta"]["cycle_minutes_pct"])
        row=dict(step_id=step["step_id"],technology="manual",rationale="Пилот",processing_min=5,processing_assumption="Новая проверка")
        self.assertLess(compare(self.p,self.changes(row))["delta"]["monthly_labor_cost_rub"],0)

    def test_valid_llm_adapter(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        reply=strategy_reply([step for step in self.p["steps"] if step["step_id"] in ids])
        with patch.object(llm,"config",return_value=("http://test.invalid/v1","test")),patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())) as send:
            response=analysis({"process":self.p,"use_llm":True})
        self.assertTrue(response["mode"].startswith("LLM"))
        self.assertEqual(send.call_count,1)
        self.assertEqual(response["recommendations"],response["strategy_reviews"]["balanced"])
        self.assertEqual([v["step_overrides"][1]["technology"] for v in response["strategies"][:3]], ["rules_api","ocr_llm_human_review","llm_assistant"])
        for variant in response["strategies"]:
            self.assertEqual(compare(self.p,variant)["edges"],self.asis(self.p)["edges"])
        self.assertAlmostEqual(response["strategies"][2]["step_overrides"][1]["processing_min"],10.8)

    def test_selective_cache_and_current_comparison(self):
        calls=[]
        def provider(req, timeout):
            body=json.loads(req.data)
            ctx=json.loads(body["messages"][1]["content"])
            calls.append(ctx)
            return io.BytesIO(json.dumps(strategy_reply(ctx["review_steps"])).encode())
        with patch.object(llm,"urlopen",side_effect=provider):
            first=analysis({"process":self.p,"use_llm":True})
            reordered=dict(reversed(list(self.p.items())))
            again=analysis({"process":reordered,"scenario":self.sc,"use_llm":True})
            self.assertEqual(again["result"]["after"]["cycle_minutes"],248)
            self.assertEqual((first["cache_status"],again["cache_status"]),("miss","hit"))
            self.assertEqual(len(calls),1)
            self.assertEqual([x["step_id"] for x in calls[0]["review_steps"]],["s1","s2","s3","s6"])
            self.assertEqual(len(calls[0]["route"]),6)
            self.assertEqual([r["source"] for r in first["recommendations"]],["llm","llm","llm","rules","rules","llm"])
            modified=copy.deepcopy(self.p)
            modified["steps"][1]["description"]="Изменён входной документ"
            self.assertEqual(analysis({"process":modified,"use_llm":True})["cache_status"],"miss")
            with patch.object(llm,"PROMPT",llm.PROMPT+" дополнение"):
                self.assertEqual(analysis({"process":self.p,"use_llm":True})["cache_status"],"miss")
            with patch.object(llm,"config",return_value=("https://test.invalid","другая-модель")):
                self.assertEqual(analysis({"process":self.p,"use_llm":True})["cache_status"],"miss")
            self.assertEqual(len(calls),4)

    def test_skip_complete_process(self):
        with patch.object(llm,"urlopen") as send:
            response=analysis({"process":self.p3,"use_llm":True})
        send.assert_not_called()
        self.assertEqual(response["cache_status"],"skipped")
        self.assertTrue(all(r["source"]=="rules" for r in response["recommendations"]))

    def test_invalid_provider_result_is_retried(self):
        with patch.object(llm,"urlopen",side_effect=lambda *a,**kw: io.BytesIO(b'{}')) as send:
            for _ in range(2):
                self.assertEqual(analysis({"process":self.p,"use_llm":True})["cache_status"],"fallback")
        self.assertEqual(send.call_count,2)

    def test_cache_shares_concurrent_calls_and_evicts(self):
        cache=llm.ReviewCache(capacity=1)
        started,release=Event(),Event()
        calls=[]
        def compute():
            calls.append(1)
            started.set()
            release.wait(3)
            return 25
        with ThreadPoolExecutor(2) as pool:
            first=pool.submit(cache.resolve,"a",compute)
            self.assertTrue(started.wait(3))
            second=pool.submit(cache.resolve,"a",compute)
            release.set()
            self.assertEqual(first.result(),(25,"miss"))
            self.assertIn(second.result(),((25,"shared"),(25,"hit")))
            self.assertEqual(len(calls),1)
        cache.resolve("b",lambda:30)
        self.assertEqual(cache.resolve("a",lambda:28),(28,"miss"))

    def test_reject_unsafe_llm_and_fallback(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        reply=strategy_reply([s for s in self.p["steps"] if s["step_id"] in ids])
        decoded=json.loads(reply["choices"][0]["message"]["content"])
        # Attempt to introduce a forbidden manual-only stage into the model result.
        extra=copy.deepcopy(decoded["decisions"][0]);extra["step_id"]="s5";decoded["decisions"][0]=extra
        reply["choices"][0]["message"]["content"]=json.dumps(decoded)
        with patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())):
            response=analysis({"process":self.p,"use_llm":True})
        self.assertEqual(response["mode"],"Локальные правила")
        self.assertEqual(response["recommendations"][4]["override"]["technology"],"manual")
        self.assertTrue(response["note"])

    def test_invalid_strategy_values_fallback(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        for field,value in [("processing_min",0),("human_control",""),("processing_assumption",""),("waiting_min",-1),("technology","unknown")]:
            reply=strategy_reply([s for s in self.p["steps"] if s["step_id"] in ids])
            decoded=json.loads(reply["choices"][0]["message"]["content"])
            next(r for r in decoded["decisions"] if r["step_id"]=="s2" and r["strategy"]=="balanced")[field]=value
            reply["choices"][0]["message"]["content"]=json.dumps(decoded)
            with patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())):
                self.assertEqual(analysis({"process":self.p,"use_llm":True})["cache_status"],"fallback",field)
        self.assertFalse(llm.cache.entries)

    def test_identical_justified_ai_variants_are_allowed(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        steps=[s for s in self.p["steps"] if s["step_id"] in ids]
        reply=strategy_reply(steps)
        decoded=json.loads(reply["choices"][0]["message"]["content"])
        for row in decoded["decisions"]:
            step=next(s for s in steps if s["step_id"]==row["step_id"])
            decision=dict(technology="none",rationale="Недостаточно данных",risk="Уточнить регламент",human_control="",processing_min=step["processing_min"],waiting_min=step["waiting_min"],processing_assumption="",waiting_assumption="")
            row.update(decision)
        reply["choices"][0]["message"]["content"]=json.dumps(decoded)
        with patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())):
            response=analysis({"process":self.p,"use_llm":True})
        self.assertEqual(response["cache_status"],"miss")
        for v in response["strategies"][:3]:
            self.assertEqual(compare(self.p,v)["delta"]["active_minutes"],0)

    def test_bad_api_input(self):
        with self.assertRaises(HTTPException) as ctx:
            evaluate({"process":{"process_id":"BAD"}})
        self.assertEqual(ctx.exception.status_code,422)

    def test_groq_request_and_rate_limit(self):
        exc = HTTPError(llm.GROQ_BASE, 429, "Rate limited", {}, None)
        with patch.object(llm, "urlopen", side_effect=exc) as send:
            reply = analysis({"process": self.p, "use_llm": True})
        request = send.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, llm.GROQ_BASE + "/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer unit-test-only")
        self.assertEqual(body["model"], llm.GROQ_MODEL)
        self.assertEqual(body["reasoning_effort"], "low")
        self.assertIs(body["include_reasoning"], False)
        self.assertNotIn("reasoning_format", body)
        self.assertEqual(body["response_format"], llm.response_schema())
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertIn('"maximum"', body["messages"][0]["content"])
        self.assertIn('"processing_assumption"', body["messages"][0]["content"])
        self.assertEqual(send.call_args.kwargs["timeout"], 9.0)
        self.assertEqual(reply["mode"], "Локальные правила")
        self.assertIn("частоту запросов", reply["note"])
        self.assertGreaterEqual(reply["elapsed_ms"], 0)

    def test_json_mode_still_rejects_missing_fields(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        reply=strategy_reply([s for s in self.p["steps"] if s["step_id"] in ids])
        decoded=json.loads(reply["choices"][0]["message"]["content"])
        del decoded["decisions"][2]["risk"]
        reply["choices"][0]["message"]["content"]=json.dumps(decoded)
        with patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())) as send:
            response=analysis({"process":self.p,"use_llm":True})
        self.assertEqual(response["cache_status"],"fallback")
        self.assertFalse(llm.cache.entries)
        self.assertEqual(send.call_count,1)

    def test_http_400_has_diagnostic_instruction(self):
        exc=HTTPError(llm.GROQ_BASE,400,"Bad Request",{},io.BytesIO(b'{"error":{"message":"invalid model"}}'))
        with patch.object(llm,"urlopen",side_effect=exc) as send:
            response=analysis({"process":self.p,"use_llm":True})
        self.assertEqual(response["cache_status"],"fallback")
        self.assertIn("diagnose_groq.py",response["note"])
        self.assertEqual(send.call_count,1)

    def test_format_400_retries_once_with_flat_json(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        reply=strategy_reply([s for s in self.p["steps"] if s["step_id"] in ids])
        exc=HTTPError(llm.GROQ_BASE,400,"Bad Request",{},io.BytesIO(b'{"error":{"code":"json_validate_failed","message":"Failed to generate JSON"}}'))
        with patch.object(llm,"urlopen",side_effect=[exc,io.BytesIO(json.dumps(reply).encode())]) as send:
            response=analysis({"process":self.p,"use_llm":True})
        self.assertEqual(response["cache_status"],"miss")
        self.assertEqual(send.call_count,2)
        self.assertEqual(json.loads(send.call_args_list[1].args[0].data)["response_format"],{"type":"json_object"})
        self.assertLess(send.call_args_list[1].kwargs["timeout"],9)

    def test_flat_duplicate_strategy_rejected(self):
        ids={r["override"]["step_id"] for r in analyze(self.p) if r["needs_llm"]}
        reply=strategy_reply([s for s in self.p["steps"] if s["step_id"] in ids])
        decoded=json.loads(reply["choices"][0]["message"]["content"])
        decoded["decisions"][1]=copy.deepcopy(decoded["decisions"][0])
        reply["choices"][0]["message"]["content"]=json.dumps(decoded)
        with patch.object(llm,"urlopen",return_value=io.BytesIO(json.dumps(reply).encode())):
            self.assertEqual(analysis({"process":self.p,"use_llm":True})["cache_status"],"fallback")
        self.assertFalse(llm.cache.entries)

    def test_missing_key_and_secret_scope(self):
        from backend.app import config
        with patch.dict(os.environ, {"LLM_API_KEY": "unrelated"}, clear=True):
            with patch.object(llm, "urlopen") as send:
                self.assertFalse(config()["llm"])
                self.assertEqual(analysis({"process": self.p, "use_llm": True})["cache_status"], "fallback")
                send.assert_not_called()
        self.assertNotIn("unit-test-only", json.dumps(config()))
        self.assertEqual(llm.api_key("https://other.invalid/v1"), "")

    def test_deadline_and_no_cache_after_timeout(self):
        release = Event()
        def slow(*args, **kwargs):
            release.wait(2)
            return io.BytesIO(b'{}')
        try:
            with patch.object(llm, "REVIEW_TIMEOUT", .05), patch.object(llm, "urlopen", side_effect=slow):
                start = perf_counter()
                reply = analysis({"process": self.p, "use_llm": True})
                self.assertLess(perf_counter()-start, .5)
                self.assertEqual(reply["cache_status"], "fallback")
                self.assertIn("Лимит ожидания", reply["note"])
                self.assertFalse(llm.cache.entries)
        finally:
            release.set()

    def test_truncated_result_rejected(self):
        reply = {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}
        with patch.object(llm, "urlopen", return_value=io.BytesIO(json.dumps(reply).encode())):
            self.assertEqual(analysis({"process": self.p, "use_llm": True})["cache_status"], "fallback")

    def test_no_external_request_on_import(self):
        with patch.object(llm, "urlopen") as send:
            response = analysis({"process": self.p})
        send.assert_not_called()
        self.assertEqual(response["mode"], "Локальные правила")


if __name__=="__main__":
    unittest.main()
