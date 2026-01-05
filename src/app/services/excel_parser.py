import json
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

HEADER_SCAN_ROWS = 60

HEADER_DATE_KEYWORDS = [
    "дата",
    "күні",
    "date",
    "transaction date",
    "posting date",
    "value date",
    "doc date",
    "дата операции",
    "күні/дата",
]
HEADER_DEBIT_CREDIT_KEYWORDS = [
    "дебет",
    "кредит",
    "debit",
    "credit",
    "дебет/дебет",
    "кредит/кредит",
]
HEADER_DESCRIPTION_KEYWORDS = [
    "назначение",
    "описание",
    "purpose",
    "description",
    "төлемнің тағайындалуы",
    "назначение платежа",
]
HEADER_COUNTERPARTY_KEYWORDS = [
    "контрагент",
    "отправитель",
    "получатель",
    "beneficiary",
    "sender",
    "получатель (атауы)",
]

DATE_PRIORITY = [
    "дата операции",
    "күні/дата",
    "дата",
    "date",
]
DESCRIPTION_PRIORITY = [
    "назначение платежа",
    "төлемнің тағайындалуы/назначение платежа",
    "назначение",
    "описание",
]
COUNTERPARTY_PRIORITY = [
    "наименование бенефициара",
    "получатель",
    "отправитель",
    "алушы/получатель",
    "жіберуші/отправитель",
]
DEBIT_PRIORITY = ["дебет / дебет", "дебет", "debit", "dr"]
CREDIT_PRIORITY = ["кредит / кредит", "кредит", "credit", "cr"]

DATE_KEYWORDS = [
    "дата",
    "күні",
    "date",
    "postingdate",
    "valuedate",
    "docdate",
    "transactiondate",
    "датаоперации",
    "күнідата",
]
AMOUNT_KEYWORDS = [
    "сумма",
    "amount",
    "итого",
    "суммаоперации",
    "sum",
    "debit",
    "credit",
    "поступление",
    "списание",
]
DESCRIPTION_KEYWORDS = [
    "назначение",
    "описание",
    "details",
    "description",
    "purpose",
    "наименование",
    "операция",
    "type",
    "memo",
    "тағайындалуы",
    "тагайындалуы",
]
COUNTERPARTY_KEYWORDS = [
    "контрагент",
    "получатель",
    "плательщик",
    "counterparty",
    "merchant",
    "beneficiary",
    "sender",
    "отправитель",
    "алушы",
    "жіберуші",
]
CURRENCY_KEYWORDS = ["currency", "валют"]
DC_KEYWORDS = ["дебет", "кредит", "debit", "credit", "dr", "cr"]
DEBIT_AMOUNT_KEYWORDS = ["дебет", "debit", "dr", "списание"]
CREDIT_AMOUNT_KEYWORDS = ["кредит", "credit", "cr", "поступление"]


def read_excel(path: Path) -> pd.DataFrame:
    sheets = pd.read_excel(path, header=None, sheet_name=None)
    best = _choose_best_sheet(sheets)
    cleaned = _clean_sheet(best)
    return cleaned


def normalize_colname(name: str) -> str:
    text = str(name).lower()
    text = text.replace("ё", "е")
    text = text.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    text = text.replace("/", " ").replace("\\", " ")
    text = re.sub(r"[:;,()]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _normalize_columns(df: pd.DataFrame) -> dict[str, str]:
    normalized = {}
    for col in df.columns:
        normalized[col] = normalize_colname(str(col))
    return normalized


def _normalize_keywords(keywords: list[str]) -> list[str]:
    return [normalize_colname(word) for word in keywords if word]


def _find_candidates(normalized: dict[str, str], keywords: list[str]) -> list[str]:
    normalized_keywords = _normalize_keywords(keywords)
    matches: list[str] = []
    for original, key in normalized.items():
        for keyword in normalized_keywords:
            if keyword and keyword in key:
                matches.append(original)
                break
    return matches


def _find_by_contains(normalized: dict[str, str], keywords: list[str]) -> str | None:
    normalized_keywords = [normalize_colname(word) for word in keywords if word]
    for keyword in normalized_keywords:
        if not keyword:
            continue
        for candidate, value in normalized.items():
            if keyword in value:
                return candidate
    return None


def _find_indicator_column(normalized: dict[str, str]) -> str | None:
    combined = _normalize_keywords(["дебеткредит", "debitcredit", "drcr"])
    debit_keys = _normalize_keywords(["дебет", "debit", "dr"])
    credit_keys = _normalize_keywords(["кредит", "credit", "cr"])

    for original, key in normalized.items():
        if any(token in key for token in combined):
            return original
        has_debit = any(token in key for token in debit_keys)
        has_credit = any(token in key for token in credit_keys)
        if has_debit and has_credit:
            return original
    return None


def _parse_direction(value: str | float | int | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if any(token in text for token in ("debit", "дебет", "debet", "dr")):
        return "out"
    if any(token in text for token in ("credit", "кредит", "cr")):
        return "in"
    return None


def _score_row(values: list[str]) -> tuple[int, int]:
    normalized_cells = [normalize_colname(value) for value in values if str(value).strip()]
    non_empty = len(normalized_cells)
    row_text = " ".join(normalized_cells)

    def has_any(words: list[str]) -> bool:
        for word in words:
            needle = normalize_colname(word)
            if needle and needle in row_text:
                return True
        return False

    score = 0
    if has_any(HEADER_DATE_KEYWORDS):
        score += 2
    if has_any(HEADER_DEBIT_CREDIT_KEYWORDS):
        score += 2
    if has_any(HEADER_DESCRIPTION_KEYWORDS):
        score += 2
    if has_any(HEADER_COUNTERPARTY_KEYWORDS):
        score += 1
    return score, non_empty


def _choose_best_sheet(sheets: dict[str, pd.DataFrame]) -> pd.DataFrame:
    best_sheet = None
    best_score = -1
    best_row = -1

    for _, sheet in sheets.items():
        scan_rows = min(HEADER_SCAN_ROWS, len(sheet))
        for row_index in range(scan_rows):
            row_values = ["" if pd.isna(val) else str(val) for val in sheet.iloc[row_index].tolist()]
            score, non_empty = _score_row(row_values)
            if score >= 4 and non_empty >= 3:
                if score > best_score or (score == best_score and row_index > best_row):
                    best_score = score
                    best_row = row_index
                    best_sheet = sheet

    if best_sheet is None:
        first_sheet = next(iter(sheets.values()))
        return first_sheet.reset_index(drop=True)

    return best_sheet.reset_index(drop=True)


def _dedupe_columns(columns: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result: list[str] = []
    for name in columns:
        base = name or "col"
        count = seen.get(base, 0) + 1
        seen[base] = count
        if count == 1:
            result.append(base)
        else:
            result.append(f"{base}_{count}")
    return result


def _clean_sheet(sheet: pd.DataFrame) -> pd.DataFrame:
    header_idx = _detect_header_row(sheet)
    if header_idx is None:
        columns = [f"col_{idx}" for idx in range(sheet.shape[1])]
        data = sheet.copy()
    else:
        raw_columns = sheet.iloc[header_idx].tolist()
        columns = []
        for idx, value in enumerate(raw_columns):
            if pd.isna(value) or str(value).strip() == "":
                columns.append(f"col_{idx}")
            else:
                columns.append(str(value).strip())
        columns = _dedupe_columns(columns)
        data = sheet.iloc[header_idx + 1 :].copy()

    data.columns = columns
    data = data.dropna(how="all")
    data = data[data.apply(lambda row: row.count() >= 2, axis=1)]

    if header_idx is not None and not data.empty:
        first_row = data.iloc[0].tolist()
        if _looks_like_index_row(first_row):
            data = data.iloc[1:]

    data = data.reset_index(drop=True)
    return data


def _looks_like_index_row(values: list[object]) -> bool:
    digit_cells = 0
    for value in values:
        if pd.isna(value):
            continue
        text = str(value).strip()
        if not text:
            continue
        if re.fullmatch(r"\d+", text):
            digit_cells += 1
            continue
        return False
    return digit_cells >= 2


def _detect_header_row(sheet: pd.DataFrame) -> int | None:
    best_score = -1
    best_row = None
    scan_rows = min(HEADER_SCAN_ROWS, len(sheet))
    for row_index in range(scan_rows):
        row_values = ["" if pd.isna(val) else str(val) for val in sheet.iloc[row_index].tolist()]
        score, non_empty = _score_row(row_values)
        if score >= 4 and non_empty >= 3:
            if score > best_score or (score == best_score and row_index > (best_row or -1)):
                best_score = score
                best_row = row_index
    return best_row


def _resolve_mapping_value(df: pd.DataFrame, value: str | None) -> str | None:
    if value is None:
        return None
    if value.startswith("idx::"):
        index_str = value.split("idx::", 1)[1]
        if not index_str.isdigit():
            raise ValueError("Mapping references missing columns")
        idx = int(index_str)
        if idx < 0 or idx >= len(df.columns):
            raise ValueError("Mapping references missing columns")
        return str(df.columns[idx])
    if value.startswith("name::"):
        return value.split("name::", 1)[1]
    return value


def _auto_detect_columns(df: pd.DataFrame) -> dict[str, str | None]:
    normalized = _normalize_columns(df)
    date_col = _find_by_contains(normalized, DATE_PRIORITY + ["күні", "дата", "date"])
    desc_col = _find_by_contains(
        normalized,
        DESCRIPTION_PRIORITY
        + ["тағайындалуы", "тагайындалуы", "purpose", "description", "назначение"],
    )
    debit_col = _find_by_contains(normalized, ["дебет"])
    credit_col = _find_by_contains(normalized, ["кредит"])
    amount_col = None
    if not (debit_col and credit_col):
        amount_col = _find_by_contains(
            normalized,
            ["сумма", "amount", "итого", "sum", "сумма операции", "суммаоперации"],
        )
    counterparty_col = _find_by_contains(
        normalized,
        [
            "наименование бенефициара",
            "получатель",
            "алушы",
            "отправитель",
            "жіберуші",
            "бенефициар",
        ],
    )
    return {
        "date": date_col,
        "description": desc_col,
        "debit": debit_col,
        "credit": credit_col,
        "amount": amount_col,
        "counterparty": counterparty_col,
    }


def get_normalized_columns(df: pd.DataFrame, limit: int = 15) -> list[dict[str, str]]:
    normalized = _normalize_columns(df)
    items = []
    for col in list(df.columns)[:limit]:
        items.append({"original": str(col), "normalized": normalized.get(col, "")})
    return items


def get_detected_mapping(df: pd.DataFrame) -> dict[str, str | None]:
    detected = _auto_detect_columns(df)
    return {
        "date": detected["date"],
        "description": detected["description"],
        "debit": detected["debit"],
        "credit": detected["credit"],
        "amount": detected["amount"],
    }


def map_columns_auto(columns: list[str]) -> dict[str, list[str]]:
    df = pd.DataFrame(columns=columns)
    normalized = _normalize_columns(df)
    return {
        "date_candidates": _find_candidates(normalized, DATE_KEYWORDS),
        "amount_candidates": _find_candidates(normalized, AMOUNT_KEYWORDS),
        "description_candidates": _find_candidates(normalized, DESCRIPTION_KEYWORDS),
    }


def get_column_suggestions(df: pd.DataFrame) -> dict[str, list[str]]:
    return map_columns_auto([str(col) for col in df.columns])


def get_sample_rows(df: pd.DataFrame, limit: int = 5) -> list[dict[str, object]]:
    def safe_value(value: object) -> object:
        if pd.isna(value):
            return None
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, (str, int, float, bool)):
            return value
        return str(value)

    rows = df.head(limit).to_dict(orient="records")
    return [{key: safe_value(value) for key, value in row.items()} for row in rows]


def _to_number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype(str)
        .str.replace("\u00a0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False),
        errors="coerce",
    )


def normalize_excel(df: pd.DataFrame, mapping: dict[str, str | None] | None = None) -> list[dict[str, object]]:
    normalized = _normalize_columns(df)
    if mapping:
        date_col = _resolve_mapping_value(df, mapping.get("date"))
        amount_col = _resolve_mapping_value(df, mapping.get("amount"))
        debit_col = _resolve_mapping_value(df, mapping.get("debit"))
        credit_col = _resolve_mapping_value(df, mapping.get("credit"))
        desc_col = _resolve_mapping_value(df, mapping.get("description"))
        counterparty_col = _resolve_mapping_value(df, mapping.get("counterparty"))
        currency_candidates = _find_candidates(normalized, CURRENCY_KEYWORDS)
        currency_col = currency_candidates[0] if currency_candidates else None
        indicator_col = None
    else:
        detected = _auto_detect_columns(df)
        currency_candidates = _find_candidates(normalized, CURRENCY_KEYWORDS)
        indicator_col = _find_indicator_column(normalized)

        date_col = detected["date"]
        desc_col = detected["description"]
        counterparty_col = detected["counterparty"]
        currency_col = currency_candidates[0] if currency_candidates else None
        debit_col = detected["debit"]
        credit_col = detected["credit"]
        amount_col = detected["amount"]

    if not date_col or not desc_col:
        raise ValueError("Cannot detect required columns")

    if mapping:
        required = [date_col, desc_col]
        if amount_col:
            required.append(amount_col)
        if debit_col:
            required.append(debit_col)
        if credit_col:
            required.append(credit_col)
        missing = [col for col in required if col and col not in df.columns]
        if missing:
            raise ValueError("Mapping references missing columns")

    use_dual_amount = amount_col is None and debit_col and credit_col
    if not amount_col and not use_dual_amount:
        raise ValueError("Cannot detect required columns")

    working = df.copy()
    working[date_col] = pd.to_datetime(working[date_col], errors="coerce", dayfirst=True)

    if use_dual_amount:
        working[debit_col] = _to_number(working[debit_col])
        working[credit_col] = _to_number(working[credit_col])
    else:
        working[amount_col] = _to_number(working[amount_col])

    items: list[dict[str, object]] = []
    for _, row in working.iterrows():
        tx_date = row.get(date_col)
        description = row.get(desc_col)
        if pd.isna(tx_date) or pd.isna(description):
            continue

        direction = None
        amount_value = None

        if use_dual_amount:
            credit_value = row.get(credit_col)
            debit_value = row.get(debit_col)

            if not pd.isna(credit_value) and float(credit_value) != 0:
                direction = "in"
                amount_value = abs(float(credit_value))
            elif not pd.isna(debit_value) and float(debit_value) != 0:
                direction = "out"
                amount_value = abs(float(debit_value))
            else:
                continue
        else:
            amount = row.get(amount_col)
            if pd.isna(amount):
                continue
            if indicator_col:
                direction = _parse_direction(row.get(indicator_col))
            if direction is None:
                direction = "in" if float(amount) >= 0 else "out"
            amount_value = abs(float(amount))

        tx_date_value: date = tx_date.date()
        raw_json = json.loads(
            json.dumps({key: None if pd.isna(val) else val for key, val in row.items()}, default=str)
        )

        items.append(
            {
                "tx_date": tx_date_value.isoformat(),
                "amount": amount_value,
                "direction": direction,
                "description": str(description),
                "counterparty": None
                if counterparty_col is None
                else None
                if pd.isna(row.get(counterparty_col))
                else str(row.get(counterparty_col)),
                "currency": None
                if currency_col is None
                else None
                if pd.isna(row.get(currency_col))
                else str(row.get(currency_col)),
                "raw_json": raw_json,
            }
        )

    return items
