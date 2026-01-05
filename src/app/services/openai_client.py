import json
import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

DEFAULT_SYSTEM_PROMPT = (
    "Ты личный финансовый аналитик. Помогаешь человеку заполнить ОПИУ и ДДС, "
    "объясняешь простыми словами, без лишних терминов. "
    "Главная цель — собрать данные и заполнить формы, чтобы их можно было скачать. "
    "Отвечай дружелюбно, по делу, и при необходимости задавай уточняющие вопросы."
)


def _client() -> OpenAI:
    return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def default_model() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def _mini_model() -> str:
    return os.getenv("OPENAI_MINI_MODEL", "gpt-5-mini")


def classify_groups(
    *,
    groups: list[dict[str, Any]],
    profile: dict[str, Any],
    statement_note: str,
    opiu_allowed: list[str],
    dds_allowed: list[str],
) -> list[dict[str, Any]]:
    if not groups:
        return []

    model = default_model()
    system = (
        "Ты классифицируешь группы банковских операций по категориям ОПИУ и ДДС. "
        "Верни JSON."
    )
    user = {
        "profile": {
            "business_name": profile.get("business_name", ""),
            "business_type": profile.get("business_type", ""),
            "notes": profile.get("notes", ""),
        },
        "statement_note": statement_note or "",
        "OPIU_ALLOWED": opiu_allowed,
        "DDS_ALLOWED": dds_allowed,
        "groups": [
            {
                "direction": item.get("direction"),
                "group_key": item.get("key"),
                "sum": item.get("sum"),
                "count": item.get("count"),
                "examples": item.get("examples", []),
            }
            for item in groups
        ],
        "schema": {
            "items": [
                {
                    "direction": "in",
                    "group_key": "...",
                    "opiu_category_name": "...",
                    "dds_category_name": "...",
                    "confidence": 0.5,
                    "short_reason": "...",
                }
            ]
        },
    }

    client = _client()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
    except TypeError:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.2,
        )
    raw = response.choices[0].message.content or ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return parsed.get("items", [])


def classify_transactions(
    *,
    items: list[dict[str, Any]],
    profile: dict[str, Any],
    context_notes: str,
    opiu_allowed: list[str],
    dds_allowed: list[str],
) -> list[dict[str, Any]]:
    if not items:
        return []

    system = (
        "Ты классификатор банковских операций. "
        "Для каждой операции выбери категорию ОПИУ и категорию ДДС "
        "строго из разрешенных списков. "
        "Если не уверен — выбирай самые общие категории: "
        "'Прочие доходы'/'Прочие расходы' или "
        "'прочие поступления'/'прочие выплаты'. "
        "Верни только JSON."
    )
    user = {
        "profile": {
            "business_name": profile.get("business_name", ""),
            "business_type": profile.get("business_type", ""),
            "notes": profile.get("notes", ""),
        },
        "context_notes": context_notes or "",
        "OPIU_ALLOWED": opiu_allowed,
        "DDS_ALLOWED": dds_allowed,
        "items": [
            {
                "id": item.get("id"),
                "direction": item.get("direction"),
                "description": item.get("description") or "",
            }
            for item in items
        ],
        "schema": {
            "items": [
                {
                    "id": 1,
                    "direction": "in",
                    "opiu_category_name": "...",
                    "dds_category_name": "...",
                    "confidence": 0.5,
                    "short_reason": "...",
                }
            ]
        },
    }

    client = _client()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]
    try:
        response = client.chat.completions.create(
            model=_mini_model(),
            messages=messages,
            response_format={"type": "json_object"},
        )
    except TypeError:
        response = client.chat.completions.create(
            model=_mini_model(),
            messages=messages,
        )
    raw = response.choices[0].message.content or ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return parsed.get("items", [])


def extract_user_updates(
    *,
    message: str,
    opiu_allowed: list[str],
    dds_allowed: list[str],
    current_totals: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    system = (
        "Извлеки из текста пользователя корректировки для ОПИУ и ДДС. "
        "Корректировки — это ДЕЛЬТА (может быть отрицательной), в тенге. "
        "Если пользователь говорит итоговую сумму по статье, вычисли дельту как "
        "итог минус текущая сумма. "
        "Если пользователь говорит про период (например 'за 2025 год'), "
        "верни period_label. "
        "Если пользователь дает бизнес-контекст или нюансы — верни notes_delta (кратко). "
        "Выручка должна попадать в ОПИУ 'Выручка' и ДДС 'реализация товаров и услуг'. "
        "Верни JSON по схеме."
    )
    user = {
        "message": message,
        "OPIU_ALLOWED": opiu_allowed,
        "DDS_ALLOWED": dds_allowed,
        "current_totals": current_totals or {},
        "schema": {
            "adjustments": [
                {
                    "opiu_category_name": "Выручка",
                    "dds_category_name": "реализация товаров и услуг",
                    "delta_amount": 150000000,
                    "note": "выручка за 2025",
                }
            ],
            "period_label": "2025",
            "notes_delta": "уточнение по бизнесу/операциям",
        },
    }
    client = _client()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]
    try:
        response = client.chat.completions.create(
            model=_mini_model(),
            messages=messages,
            response_format={"type": "json_object"},
        )
    except TypeError:
        response = client.chat.completions.create(
            model=_mini_model(),
            messages=messages,
        )
    raw = response.choices[0].message.content or ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed


def generate_chat_reply(payload: dict[str, Any]) -> str:
    model = default_model()
    system = DEFAULT_SYSTEM_PROMPT
    client = _client()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.4,
    )
    return (response.choices[0].message.content or "").strip()


def generate_playground_reply(
    *,
    message: str,
    model: str | None = None,
    system_prompt: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> str:
    model_name = (model or "").strip() or default_model()
    messages: list[dict[str, str]] = []
    if system_prompt is not None and system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt})
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": message})
    client = _client()
    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        temperature=0.4,
    )
    return (response.choices[0].message.content or "").strip()


def transcribe_audio(
    *,
    audio_bytes: bytes,
    filename: str,
    language: str | None = None,
) -> str:
    client = _client()
    file_tuple = (filename, audio_bytes)
    kwargs = {
        "model": "whisper-1",
        "file": file_tuple,
    }
    if language:
        kwargs["language"] = language
    response = client.audio.transcriptions.create(**kwargs)
    return (response.text or "").strip()
