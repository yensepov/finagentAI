import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from openpyxl import load_workbook
from pydantic import BaseModel

from src.app.db import (
    add_transactions,
    categories_count,
    delete_transactions,
    get_business_profile,
    get_categories,
    get_classification,
    get_chat_state,
    get_latest_report,
    get_report,
    get_transactions_for_summary,
    get_uploaded_file,
    get_transactions,
    get_transactions_count,
    init_db,
    insert_categories,
    insert_report,
    insert_rule,
    insert_uploaded_file,
    list_classifications,
    list_all_transactions,
    list_rules,
    list_uploaded_files,
    reset_all_data,
    reset_data,
    upsert_chat_state,
    upsert_classification,
    upsert_business_profile,
    update_uploaded_file_note,
)
from src.app.services.openai_client import (
    classify_groups as ai_classify_groups,
    DEFAULT_SYSTEM_PROMPT,
    default_model,
    classify_transactions as ai_classify_transactions,
    extract_user_updates,
    generate_chat_reply,
    generate_playground_reply,
    transcribe_audio,
)
from src.app.services.excel_parser import (
    get_column_suggestions,
    get_detected_mapping,
    get_normalized_columns,
    get_sample_rows,
    normalize_excel,
    read_excel,
)

app = FastAPI()

app.mount("/static", StaticFiles(directory="src/app/static"), name="static")
templates = Jinja2Templates(directory="src/app/templates")
UPLOAD_DIR = Path("data/uploads")
DEV_MODE = os.getenv("DEV_MODE") == "1"
CATEGORIES_FILE = Path("templates/dds_opiu_states.txt")
REPORTS_DIR = Path("data/reports")
OPIU_TEMPLATE = Path("templates/template_opiu.xlsx")
DDS_TEMPLATE = Path("templates/template_dds.xlsx")

OPIU_CATEGORIES = [
    "Выручка",
    "Себестоимость реализованных товаров и услуг",
    "Расходы по реализации",
    "Административные расходы",
    "Финансовые доходы",
    "Финансовые расходы",
    "Доля организации в прибыли (убытке) ассоциированных организаций и совместной деятельности, учитываемых по методу долевого участия",
    "Прочие доходы",
    "Прочие расходы",
    "Расходы (-) доходы (+) по подоходному налогу",
    "Прибыль (убыток) после налогообложения от прекращенной деятельности",
    "переоценка долговых финансовых инструментов, оцениваемых по справедливой стоимости через прочий совокупный доход",
    "доля в прочем совокупном доходе (убытке) ассоциированных организаций и совместной деятельности, учитываемых по методу долевого участия",
    "эффект изменения в ставке подоходного налога на отсроченный налог",
    "Хеджирование денежных потоков",
    "курсовая разница по инвестициям в зарубежные организации",
    "хеджирование чистых инвестиций в зарубежные операции",
    "прочие компоненты прочего совокупного дохода",
    "корректировка при реклассификации в составе прибыли (убытка)",
    "налоговый эффект компонентов прочей совокупной прибыли",
    "переоценка основных средств и нематериальных активов",
    "актуарные прибыли (убытки) по пенсионным обязательствам",
    "налоговый эффект компонентов прочего совокупного дохода",
    "переоценка долевых финансовых инструментов, оцениваемых по справедливой стоимости через прочий совокупный доход",
]

DDS_CATEGORIES = [
    "реализация товаров и услуг",
    "прочая выручка",
    "авансы, полученные от покупателей, заказчиков",
    "поступления по договорам страхования",
    "полученные вознаграждения",
    "прочие поступления",
    "платежи поставщикам за товары и услуги",
    "авансы, выданные поставщикам товаров и услуг",
    "выплаты по оплате труда",
    "выплата вознаграждения",
    "выплаты по договорам страхования",
    "подоходный налог и другие платежи в бюджет",
    "прочие выплаты",
    "реализация основных средств",
    "реализация нематериальных активов",
    "реализация других долгосрочных активов",
    "реализация долевых инструментов других организаций (кроме дочерних) и долей участия в совместном предпринимательстве",
    "реализация долговых инструментов других организаций",
    "возмещение при потере контроля над дочерними организациями",
    "реализация прочих финансовых активов",
    "фьючерсные и форвардные контракты, опционы и свопы",
    "полученные дивиденды",
    "полученные вознаграждения",
    "прочие поступления",
    "приобретение основных средств",
    "приобретение нематериальных активов",
    "приобретение других долгосрочных активов",
    "приобретение долевых инструментов других организаций (кроме дочерних) и долей участия в совместном предпринимательстве",
    "приобретение долговых инструментов других организаций",
    "приобретение контроля над дочерними организациями",
    "приобретение прочих финансовых активов",
    "предоставление займов",
    "фьючерсные и форвардные контракты, опционы и свопы",
    "инвестиции в ассоциированные и дочерние организации",
    "прочие выплаты",
    "эмиссия акций и других финансовых инструментов",
    "получение займов",
    "полученные вознаграждения",
    "прочие поступления",
    "погашение займов",
    "выплата вознаграждения",
    "выплата дивидендов",
    "выплаты собственникам по акциям организации",
    "прочие выбытия",
    "4. Влияние обменных курсов валют к тенге",
    "5. Влияние изменения балансовой стоимости денежных средств и их эквивалентов",
    "7. Денежные средства и их эквиваленты на начало отчетного периода",
]


class ChatRequest(BaseModel):
    message: str | None = None
    files: list[int] | None = None


class PlaygroundMessage(BaseModel):
    role: str
    content: str


class PlaygroundRequest(BaseModel):
    message: str
    model: str | None = None
    system_prompt: str | None = None
    history: list[PlaygroundMessage] | None = None


class ColumnMapping(BaseModel):
    date: str
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    description: str
    counterparty: str | None = None


class MapColumnsRequest(BaseModel):
    file_id: int
    mapping: ColumnMapping


class NoteUpdateRequest(BaseModel):
    note: str


class BusinessProfile(BaseModel):
    business_name: str | None = None
    business_type: str | None = None
    tax_mode: str | None = None
    vat_enabled: bool = False
    currency: str = "KZT"
    has_cash: bool = False
    cash_withdrawals_meaning: str | None = None
    transfers_between_own_accounts: str | None = None
    acquiring_used: bool = False
    acquiring_provider: str | None = None
    payroll_paid: bool = False
    key_suppliers: str | None = None
    key_customers: str | None = None
    notes: str | None = None


class ClassificationRequest(BaseModel):
    file_id: int
    direction: str
    group_key: str
    opiu_category_name: str | None = None
    dds_category_name: str | None = None
    confidence: float | None = None
    source: str = "manual"


class RuleRequest(BaseModel):
    scope: str
    file_id: int | None = None
    direction: str | None = None
    pattern: str
    opiu_category_name: str | None = None
    dds_category_name: str | None = None
    priority: int | None = None


class AiClassifyRequest(BaseModel):
    file_id: int
    top_n: int | None = 30


class ApplyRulesRequest(BaseModel):
    file_id: int


def parse_categories_file(path: Path) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"opiu": [], "dds": []}
    current: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper() == "[OPIU]":
            current = "opiu"
            continue
        if line.upper() == "[DDS]":
            current = "dds"
            continue
        if current:
            sections[current].append(line)
    return sections


def normalize_description(description: str) -> str:
    text = str(description or "").lower().replace("ё", "е")
    text = re.sub(r"[\t\r\n]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"kz[0-9a-z]{18,}", "<iban>", text)
    text = re.sub(r"\d{3,}", "<num>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:160]


def build_summary(rows: list[dict], top_n: int) -> dict:
    groups: dict[str, dict[str, dict]] = {"in": {}, "out": {}}
    in_sum = 0.0
    out_sum = 0.0
    count = 0
    date_min: str | None = None
    date_max: str | None = None

    for row in rows:
        direction = row.get("direction")
        if direction not in ("in", "out"):
            continue
        try:
            amount = float(row.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0

        normalized = normalize_description(row.get("description"))
        key = normalized or "<пусто>"
        group = groups[direction].setdefault(
            key,
            {"key": key, "sum": 0.0, "count": 0, "examples": [], "direction": direction},
        )
        group["sum"] += amount
        group["count"] += 1
        if len(group["examples"]) < 3:
            group["examples"].append(
                {
                    "date": row.get("tx_date") or "",
                    "amount": amount,
                    "description": row.get("description") or "",
                }
            )

        if direction == "in":
            in_sum += amount
        else:
            out_sum += amount
        count += 1

        date_value = row.get("tx_date") or ""
        if date_value:
            if date_min is None or date_value < date_min:
                date_min = date_value
            if date_max is None or date_value > date_max:
                date_max = date_value

    income_groups = sorted(groups["in"].values(), key=lambda item: item["sum"], reverse=True)
    expense_groups = sorted(groups["out"].values(), key=lambda item: item["sum"], reverse=True)
    rare_candidates = [
        item
        for direction_groups in groups.values()
        for item in direction_groups.values()
        if item["count"] <= 2
    ]
    rare_groups = sorted(
        rare_candidates, key=lambda item: abs(item["sum"]), reverse=True
    )[:top_n]

    return {
        "totals": {
            "count": count,
            "in_sum": in_sum,
            "out_sum": out_sum,
            "date_min": date_min or "",
            "date_max": date_max or "",
        },
        "top_income_groups": income_groups[:top_n],
        "top_expense_groups": expense_groups[:top_n],
        "rare_groups": rare_groups,
    }


def _collect_groups_for_ai(summary: dict) -> list[dict]:
    combined = []
    combined.extend(summary.get("top_income_groups", []))
    combined.extend(summary.get("top_expense_groups", []))
    combined.extend(summary.get("rare_groups", []))
    seen: set[tuple[str, str]] = set()
    unique = []
    for item in combined:
        direction = item.get("direction")
        key = item.get("key")
        if not direction or not key:
            continue
        pair = (direction, key)
        if pair in seen:
            continue
        seen.add(pair)
        unique.append(item)
    return unique


def _collect_groups_for_rules(file_id: int, top_n: int = 200) -> list[dict]:
    rows = get_transactions_for_summary(file_id=file_id)
    summary = build_summary(rows, top_n=top_n)
    return _collect_groups_for_ai(summary)


def classify_transaction(file_id: int, direction: str, description: str) -> tuple[str, str]:
    normalized = normalize_description(description)
    record = get_classification(file_id, direction, normalized)
    if record:
        opiu_name = record.get("opiu_category_name") or "?????? ??????"
        dds_name = record.get("dds_category_name") or "?????? ???????????"
        return opiu_name, dds_name
    if direction == "out":
        return "?????? ???????", "?????? ???????"
    return "?????? ??????", "?????? ???????????"


def build_report_sums() -> tuple[dict[str, float], dict[str, float]]:
    opiu_sums: dict[str, float] = {}
    dds_sums: dict[str, float] = {}
    for tx in list_all_transactions():
        direction = tx.get("direction")
        description = tx.get("description") or ""
        file_id = tx.get("file_id")
        if not direction or not file_id:
            continue
        try:
            amount = float(tx.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        amount_abs = abs(amount)
        opiu_name, dds_name = classify_transaction(file_id, direction, description)
        opiu_sums[opiu_name] = opiu_sums.get(opiu_name, 0.0) + amount_abs
        dds_sums[dds_name] = dds_sums.get(dds_name, 0.0) + amount_abs
    _, context = _load_chat_state()
    manual = _get_manual_adjustments(context)
    _apply_manual_adjustments(opiu_sums, manual.get("opiu", {}))
    _apply_manual_adjustments(dds_sums, manual.get("dds", {}))
    return opiu_sums, dds_sums


def _classify_transactions_for_file(file_id: int) -> int:
    if not os.getenv("OPENAI_API_KEY"):
        return 0
    rows = get_transactions_for_summary(file_id=file_id)
    if not rows:
        return 0
    profile = get_business_profile() or {}
    _, context = _load_chat_state()
    context_notes = context.get("context_notes", "")
    allowed_opiu = _allowed_opiu()
    allowed_dds = _allowed_dds()
    allowed_opiu_set = set(allowed_opiu)
    allowed_dds_set = set(allowed_dds)

    items = []
    row_map = {}
    for idx, row in enumerate(rows):
        items.append(
            {
                "id": idx,
                "direction": row.get("direction"),
                "description": row.get("description") or "",
            }
        )
        row_map[idx] = row

    saved = 0
    batch_size = 40
    for start in range(0, len(items), batch_size):
        batch = items[start : start + batch_size]
        ai_items = ai_classify_transactions(
            items=batch,
            profile=profile,
            context_notes=context_notes,
            opiu_allowed=allowed_opiu,
            dds_allowed=allowed_dds,
        )
        for item in ai_items:
            item_id = item.get("id")
            row = row_map.get(item_id)
            if not row:
                continue
            direction = row.get("direction") or item.get("direction") or ""
            opiu_name = item.get("opiu_category_name")
            dds_name = item.get("dds_category_name")
            if opiu_name not in allowed_opiu_set:
                opiu_name = "Прочие расходы" if direction == "out" else "Прочие доходы"
            if dds_name not in allowed_dds_set:
                dds_name = "прочие выплаты" if direction == "out" else "прочие поступления"
            confidence = item.get("confidence")
            group_key = normalize_description(row.get("description") or "")
            upsert_classification(
                {
                    "file_id": file_id,
                    "direction": direction,
                    "group_key": group_key,
                    "opiu_category_name": opiu_name,
                    "dds_category_name": dds_name,
                    "confidence": confidence,
                    "source": "ai",
                }
            )
            saved += 1
    return saved


def fill_template(template_path: Path, sums: dict[str, float], output_path: Path) -> None:
    workbook = load_workbook(template_path)
    sheet = workbook.active
    row_map: dict[str, int] = {}
    for cell in sheet.iter_rows(min_row=1, max_row=300, min_col=1, max_col=1):
        title_cell = cell[0]
        value = title_cell.value
        if isinstance(value, str):
            key = value.strip()
            if key and key not in row_map:
                row_map[key] = title_cell.row

    for name, amount in sums.items():
        key = str(name).strip()
        row_idx = row_map.get(key)
        if row_idx:
            sheet.cell(row=row_idx, column=4).value = amount
    workbook.save(output_path)


def build_preview_list(sums: dict[str, float], limit: int = 50) -> list[dict[str, float]]:
    items = [
        {"name": name, "amount": amount}
        for name, amount in sums.items()
        if amount and abs(amount) > 0
    ]
    items.sort(key=lambda item: item["amount"], reverse=True)
    items = items[:limit]
    if "Не учитывается" in sums and sums.get("Не учитывается"):
        present = any(item["name"] == "Не учитывается" for item in items)
        if not present:
            if len(items) >= limit:
                items[-1] = {"name": "Не учитывается", "amount": sums["Не учитывается"]}
            else:
                items.append({"name": "Не учитывается", "amount": sums["Не учитывается"]})
    return items


def _load_chat_state() -> tuple[str, dict]:
    record = get_chat_state()
    if record and record.get("context"):
        try:
            context = json.loads(record["context"])
        except json.JSONDecodeError:
            context = {}
    else:
        context = {}
    stage = record.get("stage") if record else "intro"
    return stage, context


def _save_chat_state(stage: str, context: dict) -> None:
    upsert_chat_state(stage, json.dumps(context, ensure_ascii=True))


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _allowed_opiu() -> list[str]:
    return _dedupe(OPIU_CATEGORIES)


def _allowed_dds() -> list[str]:
    return _dedupe(DDS_CATEGORIES)


def _get_manual_adjustments(context: dict) -> dict[str, dict[str, float]]:
    manual = context.get("manual_adjustments", {})
    opiu = manual.get("opiu", {}) if isinstance(manual, dict) else {}
    dds = manual.get("dds", {}) if isinstance(manual, dict) else {}
    return {"opiu": opiu if isinstance(opiu, dict) else {}, "dds": dds if isinstance(dds, dict) else {}}


def _apply_manual_adjustments(sums: dict[str, float], adjustments: dict[str, float]) -> None:
    for name, delta in adjustments.items():
        try:
            delta_value = float(delta or 0)
        except (TypeError, ValueError):
            delta_value = 0.0
        if not delta_value:
            continue
        sums[name] = sums.get(name, 0.0) + delta_value

def _append_files(context: dict, files: list[int]) -> None:
    existing = context.get("files", [])
    if not isinstance(existing, list):
        existing = []
    merged = list(dict.fromkeys(existing + files))
    context["files"] = merged


def _build_downloads(report_id: int) -> dict:
    return {
        "opiu": f"/api/reports/download/{report_id}/opiu",
        "dds": f"/api/reports/download/{report_id}/dds",
    }


def _summary_for_files(file_ids: list[int]) -> dict:
    rows: list[dict] = []
    for file_id in file_ids:
        rows.extend(get_transactions_for_summary(file_id=file_id))
    return build_summary(rows, top_n=20) if rows else {"top_income_groups": [], "top_expense_groups": []}


def _extract_signals(summary: dict) -> list[str]:
    return []



def _normalize_text(message: str) -> str:
    return (message or "").lower().strip()



def _is_greeting(message: str) -> bool:
    return message.startswith(("привет", "здравствуйте", "добрый", "hi", "hello"))



def _format_kzt(amount: float) -> str:
    value = round(float(amount or 0), 2)
    return f"{value:,.0f}".replace(",", " ") + " KZT"


def _build_period_label(context: dict, date_min: str, date_max: str) -> str:
    label = (context.get("period_label") or "").strip()
    if label and date_min and date_max:
        return f"{label} / {date_min} - {date_max}"
    if label:
        return label
    if date_min and date_max:
        return f"{date_min} - {date_max}"
    return ""


def _sum_by_keyword(sums: dict[str, float], keyword: str) -> float | None:
    total = 0.0
    found = False
    keyword = keyword.lower()
    for name, amount in sums.items():
        if keyword in str(name).lower():
            total += amount
            found = True
    return total if found else None


def _only_not_counted(sums: dict[str, float]) -> bool:
    for name, amount in sums.items():
        if not amount:
            continue
        if str(name).strip() not in ("?????? ??????", "?????? ???????"):
            return False
    return True



def _pick_category_by_keyword(categories: list[str], keyword: str) -> str | None:
    keyword = keyword.lower()
    for name in categories:
        if str(name).strip().lower() == keyword:
            return name
    for name in categories:
        if keyword in str(name).lower():
            return name
    return None


def _make_reply(payload: dict, fallback: str) -> str:
    if os.getenv("OPENAI_API_KEY"):
        try:
            reply = generate_chat_reply(payload)
            if reply:
                return reply
        except Exception:
            pass
    return fallback


def _should_generate_reports(message: str) -> bool:
    text = _normalize_text(message)
    triggers = ("сформируй", "сформировать", "отчет", "отчёт", "скач", "экспорт")
    return any(trigger in text for trigger in triggers)


def _extract_rule_pattern(message: str) -> str | None:
    match = re.search(r"[«'\"]([^»'\"]{3,80})[»'\"]", message)
    if match:
        return match.group(1)
    match = re.search(r"не\s+учитыва(й|ть)\s+(.{3,80})", message, re.IGNORECASE)
    if match:
        return match.group(2).strip()
    return None

@app.on_event("startup")
def on_startup() -> None:
    init_db()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if categories_count() == 0 and CATEGORIES_FILE.exists():
        data = parse_categories_file(CATEGORIES_FILE)
        insert_categories("opiu", data.get("opiu", []))
        insert_categories("dds", data.get("dds", []))


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "app_name": "FinAgent"})


async def _chat_logic(message: str | None, files: list[int] | None):
    stage, context = _load_chat_state()
    message = (message or "").strip()
    files = files or []

    if files:
        _append_files(context, files)

    manual = _get_manual_adjustments(context)
    applied: list[dict] = []

    if message:
        updates: dict = {}
        if os.getenv("OPENAI_API_KEY"):
            current_opiu, current_dds = build_report_sums()
            updates = extract_user_updates(
                message=message,
                opiu_allowed=_allowed_opiu(),
                dds_allowed=_allowed_dds(),
                current_totals={"opiu": current_opiu, "dds": current_dds},
            )
        for adj in updates.get("adjustments", []) or []:
            opiu_name = adj.get("opiu_category_name")
            dds_name = adj.get("dds_category_name")
            delta_amount = adj.get("delta_amount")
            try:
                delta_value = float(delta_amount or 0)
            except (TypeError, ValueError):
                delta_value = 0.0
            if not delta_value:
                continue
            if opiu_name in _allowed_opiu():
                manual["opiu"][opiu_name] = manual["opiu"].get(opiu_name, 0.0) + delta_value
            if dds_name in _allowed_dds():
                manual["dds"][dds_name] = manual["dds"].get(dds_name, 0.0) + delta_value
            applied.append(
                {
                    "opiu_category_name": opiu_name,
                    "dds_category_name": dds_name,
                    "delta_amount": delta_value,
                }
            )
        period_label = (updates.get("period_label") or "").strip()
        if period_label:
            context["period_label"] = period_label
        notes_delta = (updates.get("notes_delta") or "").strip()
        if notes_delta:
            existing = context.get("context_notes", "")
            context["context_notes"] = f"{existing}\n{notes_delta}".strip() if existing else notes_delta

    context["manual_adjustments"] = manual
    stage = "active"
    _save_chat_state(stage, context)

    opiu_sums, dds_sums = build_report_sums()
    totals_payload = {"opiu": opiu_sums, "dds": dds_sums}

    downloads: dict | None = None
    if not message and not files:
        reply = (
            "Привет! Я помогу заполнить ОПИУ и ДДС. "
            "Расскажите про выручку и расходы или загрузите банковские выписки."
        )
    else:
        fallback = "Принял. Я обновил ОПИУ и ДДС. Если нужно — уточните период или загрузите выписки."
        payload = {
            "message": message,
            "files": files,
            "applied_adjustments": applied,
            "period_label": context.get("period_label", ""),
            "context_notes": context.get("context_notes", ""),
            "totals": totals_payload,
            "goal": "????????? ???? ? ??? ? ????????? ?????????? ?????????? ???????? ???????.",
        }
        reply = _make_reply(payload, fallback)

    if message and _should_generate_reports(message):
        report = await generate_reports()
        downloads = {
            "opiu": report.get("opiu_download_url"),
            "dds": report.get("dds_download_url"),
        }

    response = {"reply": reply, "stage": stage}
    if downloads:
        response["downloads"] = downloads
    return response


@app.post("/api/chat")
async def chat(payload: ChatRequest):
    return await _chat_logic(payload.message, payload.files)


@app.get("/api/chat")
async def chat_get(message: str | None = Query(default=None)):
    return await _chat_logic(message, [])


@app.get("/api/playground/defaults")
async def playground_defaults():
    return {"model": default_model(), "system_prompt": DEFAULT_SYSTEM_PROMPT}


@app.post("/api/playground/chat")
async def playground_chat(payload: PlaygroundRequest):
    if not os.getenv("OPENAI_API_KEY"):
        return {"reply": "OPENAI_API_KEY не настроен."}

    history: list[dict[str, str]] = []
    for item in payload.history or []:
        if item.role in ("user", "assistant"):
            history.append({"role": item.role, "content": item.content})

    system_prompt = payload.system_prompt
    if system_prompt is None:
        system_prompt = DEFAULT_SYSTEM_PROMPT

    try:
        reply = generate_playground_reply(
            message=payload.message,
            model=payload.model,
            system_prompt=system_prompt,
            history=history,
        )
    except Exception:
        raise HTTPException(status_code=500, detail="Не удалось получить ответ от модели")
    return {"reply": reply}


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...), language: str = Form(default="ru")):
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(status_code=400, detail="OPENAI_API_KEY is required")
    if not file.filename:
        raise HTTPException(status_code=400, detail="File is required")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio")
    ffmpeg_cmd = os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg")
    if not ffmpeg_cmd:
        candidates = glob.glob(
            os.path.join(
                os.getenv("LOCALAPPDATA", ""),
                "Microsoft",
                "WinGet",
                "Packages",
                "Gyan.FFmpeg_*",
                "ffmpeg-*",
                "bin",
                "ffmpeg.exe",
            )
        )
        ffmpeg_cmd = candidates[0] if candidates else None
    if not ffmpeg_cmd:
        raise HTTPException(status_code=500, detail="ffmpeg not found")

    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / (file.filename or "audio.webm")
        output_path = Path(tmpdir) / "audio.wav"
        input_path.write_bytes(content)
        if os.getenv("DEBUG_AUDIO") == "1":
            print(f"WEBM size: {input_path.stat().st_size} bytes")
        try:
            subprocess.run(
                [
                    ffmpeg_cmd,
                    "-y",
                    "-i",
                    str(input_path),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-vn",
                    str(output_path),
                ],
                check=True,
                capture_output=True,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=500, detail="ffmpeg not found") from exc
        except subprocess.CalledProcessError as exc:
            if os.getenv("DEBUG_AUDIO") == "1":
                try:
                    stderr = exc.stderr.decode(errors="ignore") if isinstance(exc.stderr, bytes) else exc.stderr
                    print(f"FFMPEG STDERR: {stderr}")
                except Exception:
                    pass
            raise HTTPException(status_code=500, detail="Audio conversion failed") from exc
        wav_bytes = output_path.read_bytes()
        if os.getenv("DEBUG_AUDIO") == "1":
            print(f"WAV size: {output_path.stat().st_size} bytes")
            debug_dir = Path("data/debug_audio")
            debug_dir.mkdir(parents=True, exist_ok=True)
            debug_webm = debug_dir / "last.webm"
            debug_wav = debug_dir / "last.wav"
            debug_webm.write_bytes(input_path.read_bytes())
            debug_wav.write_bytes(wav_bytes)
            print(f"Saved debug files: {debug_webm} {debug_wav}")
        try:
            with wave.open(str(output_path), "rb") as wav_file:
                frames = wav_file.getnframes()
                rate = wav_file.getframerate()
                duration = frames / float(rate or 1)
                sample_bytes = wav_file.readframes(frames)
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Invalid audio") from exc
        if duration < 0.6:
            raise HTTPException(status_code=400, detail="Audio too short")
        # Some devices report very low amplitude despite audible input.
        # Only enforce duration check to avoid false "too quiet" errors.
        try:
            text = transcribe_audio(
                audio_bytes=wav_bytes,
                filename=output_path.name,
                language=language,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Transcription failed") from exc
    return {"text": text}


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), note: str | None = Form(default=None)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="File is required")

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_name = Path(file.filename).name.replace(" ", "_")
    stored_name = f"{timestamp}_{safe_name}"
    stored_path = UPLOAD_DIR / stored_name

    content = await file.read()
    stored_path.write_bytes(content)

    mime_type = file.content_type or "application/octet-stream"
    filename_lower = safe_name.lower()
    is_excel = filename_lower.endswith((".xlsx", ".xls"))
    is_pdf = filename_lower.endswith(".pdf")

    parse_status = "parse_failed"
    transactions_count = 0
    file_id = insert_uploaded_file(
        filename=file.filename,
        stored_path=str(stored_path),
        mime_type=mime_type,
        parse_status=parse_status,
        note=note or "",
    )

    if is_pdf:
        parse_status = "pdf_saved"
    elif is_excel:
        try:
            df = read_excel(stored_path)
            normalized = normalize_excel(df)
            transactions_count = add_transactions(file_id, normalized)
            _classify_transactions_for_file(file_id)
            parse_status = "excel_parsed"
        except ValueError as exc:
            suggestions = get_column_suggestions(df) if "df" in locals() else {}
            insert_uploaded_file(
                filename=file.filename,
                stored_path=str(stored_path),
                mime_type=mime_type,
                parse_status="parse_failed",
                overwrite_id=file_id,
                note=note or "",
            )
            return JSONResponse(
                status_code=400,
                content={
                    "file_id": file_id,
                    "filename": file.filename,
                    "parse_status": "parse_failed",
                    "transactions_count": 0,
                    "error": str(exc),
                    "columns": list(df.columns) if "df" in locals() else [],
                    "sample_rows": get_sample_rows(df, limit=5) if "df" in locals() else [],
                    "suggestion": suggestions,
                    "detected_mapping": get_detected_mapping(df) if "df" in locals() else {},
                    "normalized_columns": get_normalized_columns(df, limit=15) if "df" in locals() else [],
                },
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Failed to parse Excel") from exc
    else:
        raise HTTPException(status_code=400, detail="Unsupported file type")

    insert_uploaded_file(
        filename=file.filename,
        stored_path=str(stored_path),
        mime_type=mime_type,
        parse_status=parse_status,
        overwrite_id=file_id,
        note=note or "",
    )

    return {
        "file_id": file_id,
        "filename": file.filename,
        "parse_status": parse_status,
        "transactions_count": transactions_count,
    }


@app.get("/api/files")
async def files_list():
    items = []
    for item in list_uploaded_files():
        item["transactions_count"] = get_transactions_count(item["id"])
        items.append(
            {
                "id": item["id"],
                "filename": item["filename"],
                "parse_status": item["parse_status"],
                "created_at": item["created_at"],
                "transactions_count": item["transactions_count"],
                "note": item.get("note", ""),
            }
        )
    return items


@app.get("/api/transactions")
async def transactions_list(file_id: int = Query(...), limit: int = Query(200, ge=1, le=1000)):
    items = get_transactions(file_id=file_id, limit=limit)
    return items


@app.get("/api/categories")
async def get_categories_list():
    return {"opiu": get_categories("opiu"), "dds": get_categories("dds")}


@app.get("/api/classifications")
async def classifications_list(file_id: int = Query(...)):
    return list_classifications(file_id)


@app.post("/api/classifications")
async def create_classification(payload: ClassificationRequest):
    if payload.direction not in ("in", "out"):
        raise HTTPException(status_code=400, detail="Invalid direction")
    upsert_classification(payload.model_dump())
    return {"ok": True}


@app.post("/api/rules")
async def create_rule(payload: RuleRequest):
    if payload.scope not in ("global", "file"):
        raise HTTPException(status_code=400, detail="Invalid scope")
    insert_rule(payload.model_dump())
    return {"ok": True}


@app.post("/api/apply-rules")
async def apply_rules(payload: ApplyRulesRequest):
    record = get_uploaded_file(payload.file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    groups = _collect_groups_for_rules(payload.file_id)
    existing = list_classifications(payload.file_id)
    existing_map = {(item["direction"], item["group_key"]): item for item in existing}
    rules = list_rules(payload.file_id)

    applied = 0
    for group in groups:
        direction = group.get("direction")
        group_key = group.get("key")
        if not direction or not group_key:
            continue
        current = existing_map.get((direction, group_key))
        if current and current.get("source") == "manual":
            continue

        matched = None
        for rule in rules:
            rule_direction = rule.get("direction")
            if rule_direction and rule_direction != direction:
                continue
            pattern = rule.get("pattern") or ""
            if pattern and pattern in group_key:
                matched = rule
                break
        if not matched:
            continue

        upsert_classification(
            {
                "file_id": payload.file_id,
                "direction": direction,
                "group_key": group_key,
                "opiu_category_name": matched.get("opiu_category_name"),
                "dds_category_name": matched.get("dds_category_name"),
                "confidence": 0.9,
                "source": "rule",
            }
        )
        applied += 1

    return {"applied": applied}


@app.get("/api/classification-status")
async def classification_status(file_id: int = Query(...)):
    record = get_uploaded_file(file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    groups = _collect_groups_for_rules(file_id)
    total_groups = len(groups)
    existing = list_classifications(file_id)
    existing_map = {(item["direction"], item["group_key"]): item for item in existing}

    classified_groups = 0
    low_confidence_groups = 0
    sources: dict[str, int] = {"manual": 0, "rule": 0, "ai": 0}

    for group in groups:
        direction = group.get("direction")
        group_key = group.get("key")
        if not direction or not group_key:
            continue
        current = existing_map.get((direction, group_key))
        if not current:
            continue
        classified_groups += 1
        source = current.get("source")
        if source in sources:
            sources[source] += 1
        confidence = current.get("confidence")
        if confidence is not None and confidence < 0.65:
            low_confidence_groups += 1

    return {
        "total_groups": total_groups,
        "classified_groups": classified_groups,
        "low_confidence_groups": low_confidence_groups,
        "sources": sources,
    }

@app.get("/api/summary")
async def get_summary(file_id: int | None = Query(default=None), top_n: int = Query(30, ge=1, le=200)):
    files_included: list[dict] = []
    if file_id is not None:
        record = get_uploaded_file(file_id)
        if record is None:
            raise HTTPException(status_code=404, detail="File not found")
        files_included = [record]
    else:
        files_included = list_uploaded_files()

    rows = get_transactions_for_summary(file_id=file_id)
    summary = build_summary(rows, top_n=top_n)
    _, context = _load_chat_state()
    period = _build_period_label(context, summary["totals"].get("date_min", ""), summary["totals"].get("date_max", ""))

    profile = get_business_profile() or {}
    profile_payload = {
        "business_name": profile.get("business_name", ""),
        "business_type": profile.get("business_type", ""),
        "notes": profile.get("notes", ""),
    }

    statement_notes = [
        {
            "file_id": item["id"],
            "filename": item["filename"],
            "note": item.get("note", ""),
        }
        for item in files_included
    ]

    return {
        "scope": {
            "file_id": file_id,
            "files_included": [item["id"] for item in files_included],
        },
        "profile": profile_payload,
        "statement_notes": statement_notes,
        "totals": summary["totals"],
        "period": period,
        "top_income_groups": summary["top_income_groups"],
        "top_expense_groups": summary["top_expense_groups"],
        "rare_groups": summary["rare_groups"],
    }


@app.post("/api/reports/generate")
async def generate_reports():
    if not OPIU_TEMPLATE.exists() or not DDS_TEMPLATE.exists():
        raise HTTPException(status_code=500, detail="Templates not found")

    opiu_sums, dds_sums = build_report_sums()
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    opiu_path = REPORTS_DIR / f"opiu_{timestamp}.xlsx"
    dds_path = REPORTS_DIR / f"dds_{timestamp}.xlsx"

    fill_template(OPIU_TEMPLATE, opiu_sums, opiu_path)
    fill_template(DDS_TEMPLATE, dds_sums, dds_path)

    report_id = insert_report("all", str(opiu_path), str(dds_path))
    return {
        "report_id": report_id,
        "opiu_download_url": f"/api/reports/download/{report_id}/opiu",
        "dds_download_url": f"/api/reports/download/{report_id}/dds",
        "preview": {
            "opiu": build_preview_list(opiu_sums),
            "dds": build_preview_list(dds_sums),
        },
    }


@app.get("/api/reports/latest")
async def latest_report():
    report = get_latest_report()
    return report


@app.get("/api/reports/preview")
async def report_preview(report_id: int = Query(...)):
    report = get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    opiu_sums, dds_sums = build_report_sums()
    return {"opiu": build_preview_list(opiu_sums), "dds": build_preview_list(dds_sums)}


@app.get("/api/reports/current")
async def report_current():
    opiu_sums, dds_sums = build_report_sums()
    return {"opiu": build_preview_list(opiu_sums), "dds": build_preview_list(dds_sums)}


@app.get("/api/reports/download/{report_id}/{report_type}")
async def download_report(report_id: int, report_type: str):
    report = get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    if report_type == "opiu":
        path = Path(report["opiu_path"])
        filename = path.name
    elif report_type == "dds":
        path = Path(report["dds_path"])
        filename = path.name
    else:
        raise HTTPException(status_code=400, detail="Invalid report type")

    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, filename=filename)


@app.post("/api/ai/classify-groups")
async def ai_classify(payload: AiClassifyRequest):
    record = get_uploaded_file(payload.file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    top_n = payload.top_n or 30
    rows = get_transactions_for_summary(file_id=payload.file_id)
    summary = build_summary(rows, top_n=top_n)
    groups = _collect_groups_for_ai(summary)

    existing = list_classifications(payload.file_id)
    existing_keys = {(item["direction"], item["group_key"]) for item in existing}
    pending = [
        item
        for item in groups
        if (item.get("direction"), item.get("key")) not in existing_keys
    ]

    if not pending:
        return {"count_classified": 0, "items": []}

    pending = pending[:60]
    profile = get_business_profile() or {}
    statement_note = record.get("note", "")

    opiu_allowed = _allowed_opiu()
    dds_allowed = _allowed_dds()

    items: list[dict] = []
    batch_size = 40
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        ai_items = ai_classify_groups(
            groups=batch,
            profile=profile,
            statement_note=statement_note,
            opiu_allowed=opiu_allowed,
            dds_allowed=dds_allowed,
        )
        items.extend(ai_items)

    allowed_opiu = set(opiu_allowed)
    allowed_dds = set(dds_allowed)
    valid_pairs = {(item.get("direction"), item.get("key")) for item in pending}
    saved_items: list[dict] = []
    for item in items:
        direction = item.get("direction")
        group_key = item.get("group_key")
        if (direction, group_key) not in valid_pairs:
            continue
        opiu_name = item.get("opiu_category_name")
        dds_name = item.get("dds_category_name")
        confidence = item.get("confidence")
        if opiu_name not in allowed_opiu:
            opiu_name = "Не учитывается"
            confidence = 0.2
        if dds_name not in allowed_dds:
            dds_name = "Не учитывается"
            confidence = 0.2

        upsert_classification(
            {
                "file_id": payload.file_id,
                "direction": direction,
                "group_key": group_key,
                "opiu_category_name": opiu_name,
                "dds_category_name": dds_name,
                "confidence": confidence,
                "source": "ai",
            }
        )
        saved_items.append(
            {
                "direction": direction,
                "group_key": group_key,
                "opiu_category_name": opiu_name,
                "dds_category_name": dds_name,
                "confidence": confidence,
                "short_reason": item.get("short_reason", ""),
            }
        )

    return {"count_classified": len(saved_items), "items": saved_items}


@app.get("/api/upload/diagnose")
async def diagnose_upload(file_id: int = Query(...)):
    record = get_uploaded_file(file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    stored_path = Path(record["stored_path"])
    if not stored_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    if not stored_path.name.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="File is not an Excel document")

    df = read_excel(stored_path)
    return {
        "file_id": file_id,
        "columns": list(df.columns),
        "sample_rows": get_sample_rows(df, limit=5),
    }


@app.post("/api/upload/map_columns")
async def map_columns(payload: MapColumnsRequest):
    record = get_uploaded_file(payload.file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    stored_path = Path(record["stored_path"])
    if not stored_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    if not stored_path.name.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="File is not an Excel document")

    df = read_excel(stored_path)
    mapping = payload.mapping.model_dump()
    try:
        normalized = normalize_excel(df, mapping=mapping)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    delete_transactions(payload.file_id)
    transactions_count = add_transactions(payload.file_id, normalized)
    insert_uploaded_file(
        filename=record["filename"],
        stored_path=record["stored_path"],
        mime_type=record["mime_type"],
        parse_status="excel_parsed",
        overwrite_id=payload.file_id,
        note=record.get("note", ""),
    )

    return {
        "transactions_count": transactions_count,
        "parse_status": "excel_parsed",
    }


@app.patch("/api/files/{file_id}/note")
async def update_note(file_id: int, payload: NoteUpdateRequest):
    record = get_uploaded_file(file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="File not found")

    update_uploaded_file_note(file_id, payload.note)
    return {"ok": True}


@app.post("/api/dev/reset")
async def dev_reset():
    if not DEV_MODE:
        raise HTTPException(status_code=403, detail="DEV_MODE required")

    reset_data()
    if UPLOAD_DIR.exists():
        for item in UPLOAD_DIR.iterdir():
            if item.is_file():
                item.unlink(missing_ok=True)
    return {"ok": True}

@app.post("/api/chat/clear")
async def clear_chat():
    reset_all_data()
    if UPLOAD_DIR.exists():
        for item in UPLOAD_DIR.iterdir():
            if item.is_file():
                item.unlink(missing_ok=True)
    if REPORTS_DIR.exists():
        for item in REPORTS_DIR.iterdir():
            if item.is_file():
                item.unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/profile")
async def get_profile():
    profile = get_business_profile()
    if profile is None:
        return {
            "business_name": "",
            "business_type": "",
            "tax_mode": "",
            "vat_enabled": False,
            "currency": "KZT",
            "has_cash": False,
            "cash_withdrawals_meaning": "",
            "transfers_between_own_accounts": "",
            "acquiring_used": False,
            "acquiring_provider": "",
            "payroll_paid": False,
            "key_suppliers": "",
            "key_customers": "",
            "notes": "",
            "updated_at": "",
        }
    return profile


@app.put("/api/profile")
async def put_profile(payload: BusinessProfile):
    data = payload.model_dump()
    data["updated_at"] = datetime.utcnow().isoformat(timespec="seconds")
    upsert_business_profile(data)
    return {"ok": True}
