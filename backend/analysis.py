"""Deterministic recommendations and explicitly editable pilot assumptions."""
ROUTES = {
    "data_entry": ("rules_api", "Передавать структурированные поля формы через API с проверкой формата.", "Проверить соответствие полей и доступность API."),
    "rule_check": ("rules_api", "Выполнять сверку полей по версионируемым правилам и сохранять причины расхождений.", "Согласовать справочник правил и порядок обработки исключений."),
    "data_lookup": ("rules_api", "Получать записи по ключу из источника и сверять дату выгрузки.", "Проверить права доступа и соответствие идентификаторов."),
    "document_analysis": ("ocr_llm_human_review", "Извлекать поля документа в черновик со ссылками на оригинал.", "Ошибки распознавания требуют проверки полей и плохо читаемых страниц."),
    "reporting": ("template_automation", "Заполнять утверждённые поля отчёта из проверенной выгрузки.", "Согласовать шаблон, единицы измерения и источники цифр."),
    "notification": ("template_automation", "Подставлять реквизиты в утверждённый шаблон уведомления.", "Проверять адрес, доставку и дубликаты отправки."),
}


def analyze(process):
    total_wait = sum(s["waiting_min"] for s in process["steps"])
    result = []
    for s in process["steps"]:
        active, wait = s["processing_min"], s["waiting_min"]
        hours = active*process["monthly_volume"]/60
        load = active >= 5 or (active >= 1 and hours >= 40)
        queue = wait >= 30 and wait >= active and wait >= .15*total_wait
        errors = s.get("error_rate", 0) >= .05
        signals = []
        if load:
            signals.append(f"Работа занимает {active:g} мин на экземпляр и {hours:.2f} ч в месяц.")
        if queue:
            signals.append(f"Очередь занимает {wait:g} мин, или {wait/total_wait:.1%} всего ожидания.")
        if errors:
            signals.append(f'Доля ошибок {s["error_rate"]:.1%} достигает порога 5%.')
        service = s["role"].strip().casefold() == "сервис"
        manual = s["automation_policy"] == "manual_only"
        route = ROUTES.get(s["action_type"])
        description = (s["name"]+" "+s.get("description", "")).casefold()
        if s["action_type"] == "reporting" and any(w in description for w in ("текст", "комментари", "пояснен", "comment")):
            route = ("llm_assistant", "Составлять черновик пояснения по проверенным показателям.", "Автор сверяет каждую цифру с источником.")
        change = {"step_id": s["step_id"], "technology": "manual" if manual else "none"}
        risk = "Пересмотреть решение при изменении нагрузки или данных о качестве."
        if manual:
            reason = f'Ответственность и выполнение закреплены за ролью «{s["role"]}».'
        elif service:
            reason = "Действие уже выполняет сервис. Изучите причины задержек по журналу операций."
        elif route and (load or errors):
            tech, reason, risk = route
            factor = .8 if tech in ("llm_assistant", "ocr_llm_human_review") else .75
            change.update(technology=tech, processing_factor=factor,
                          processing_assumption=f"Пилотная гипотеза: сокращение работы на {1-factor:.0%}. Проверить хронометражем с учётом исправлений.")
            if s["automation_policy"] == "human_review" or tech in ("llm_assistant", "ocr_llm_human_review"):
                change["human_control"] = f'{s["role"]} сверяет результат с первоисточником, исправляет расхождения и подтверждает передачу дальше.'
        else:
            reason = "Показатели ниже порогов отбора." if not signals else "Данных недостаточно для выбора автоматизации выполнения этого действия."
        if queue and not service:
            change.update(waiting_factor=.9, waiting_assumption=f'Выделить регулярное окно для роли «{s["role"]}». Гипотезу о сокращении очереди на 10% проверить по времени поступления и начала обработки.')
        change["rationale"] = reason
        result.append(dict(signals=signals, risk=risk, override=change, source="rules",
                           needs_llm=not manual and not service and (load or errors)))
    return result
