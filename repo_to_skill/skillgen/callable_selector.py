from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CallableSelectionItem:
    interface: dict[str, Any]
    score: float
    reasons: list[str] = field(default_factory=list)
    intent_terms: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CallableBundleSelection:
    need_summary: str
    selection_source: str
    items: list[CallableSelectionItem]
    weak_candidates: list[CallableSelectionItem] = field(default_factory=list)


_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")
_CJK_QUERY_ALIASES = {
    "工作量": ("workload",),
    "计算": ("calculate", "compute"),
    "查询": ("query", "lookup"),
    "工资": ("salary", "wage"),
    "薪资": ("salary", "wage"),
    "加班": ("work", "workload", "overtime"),
    "时长": ("time", "length", "hour", "hours"),
    "工时": ("work", "time", "hour", "hours"),
    "调休": ("leave", "day", "days", "compensatory"),
    "休假": ("leave", "day", "days"),
    "天数": ("day", "days"),
    "员工": ("employee", "staff", "person"),
    "人员": ("employee", "staff", "person"),
}
_CONCEPT_VARIANTS = {
    "workload": (("work", "hours"), ("work", "hour")),
}
_ACTIONS = set(
    "add calculate call check compute count create delete edit execute fetch find get list load "
    "look lookup patch post process put query read remove retrieve run save search select set "
    "show update up view".split()
)
_GENERIC_TERMS = set(
    "api ashx controller data dto endpoint handler http id info main model name request "
    "response result service type unknown".split()
)
_SUBJECTS = {"employee", "employees", "person", "staff", "user", "users"}
_QUALIFIERS = {"date", "day", "days", "hour", "hours", "time", "work"}
_IDENTITY_FIELDS = ("slug", "handler_symbol", "route", "business_method")
_INTENT_FIELDS = (*_IDENTITY_FIELDS, "response_model", "response_fields")
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "for",
    "from",
    "in",
    "into",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}
_FIELD_WEIGHTS = {
    "slug": 4.0,
    "handler_symbol": 3.5,
    "route": 3.0,
    "business_method": 3.0,
    "request_model": 2.0,
    "response_model": 2.0,
    "request_fields": 2.5,
    "response_fields": 2.0,
    "field_types": 0.5,
    "framework": 1.0,
    "stack": 1.0,
    "side_effects": 0.5,
}


def _split_identifier(value: str) -> str:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    spaced = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", spaced)
    return re.sub(r"[_\-/.:]+", " ", spaced)


def _tokens(value: str) -> list[str]:
    normalized = re.sub(r"\bwork\s+load\b", "workload", _split_identifier(value).lower())
    return [token for token in _TOKEN_RE.findall(normalized) if token not in _STOPWORDS]


def _query_tokens(value: str) -> list[str]:
    tokens = _tokens(value)
    for phrase, aliases in _CJK_QUERY_ALIASES.items():
        if phrase in value:
            tokens.extend(aliases)
    return tokens


def _field_tokens(interface: dict[str, Any]) -> dict[str, list[str]]:
    request = interface.get("request") if isinstance(interface.get("request"), dict) else {}
    response = interface.get("response") if isinstance(interface.get("response"), dict) else {}
    fields: dict[str, list[str]] = {
        "slug": _tokens(str(interface.get("slug") or "")),
        "handler_symbol": _tokens(str(interface.get("handler_symbol") or "")),
        "route": _tokens(str(interface.get("route") or "")),
        "business_method": _tokens(str(interface.get("business_method") or "")),
        "request_model": _tokens(str(request.get("model_name") or "")),
        "response_model": _tokens(str(response.get("model_name") or "")),
        "framework": _tokens(str(interface.get("framework") or "")),
        "stack": _tokens(str(interface.get("stack") or "")),
        "side_effects": _tokens(str(interface.get("side_effects") or "")),
    }
    fields["request_fields"] = _contract_field_tokens(request, "name")
    fields["response_fields"] = _contract_field_tokens(response, "name")
    fields["field_types"] = _contract_field_tokens(request, "type") + _contract_field_tokens(
        response, "type"
    )
    return fields


def _contract_field_tokens(contract: dict[str, Any], key: str) -> list[str]:
    tokens: list[str] = []
    for item in contract.get("fields") or []:
        if not isinstance(item, dict):
            continue
        tokens.extend(_tokens(str(item.get(key) or "")))
    return tokens


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _slug(interface: dict[str, Any]) -> str:
    return str(interface.get("slug") or "").strip()


def _idf(field_tokens: list[dict[str, list[str]]]) -> dict[str, float]:
    document_count = len(field_tokens)
    frequencies: dict[str, int] = {}
    for fields in field_tokens:
        unique = set(token for values in fields.values() for token in values)
        for token in unique:
            frequencies[token] = frequencies.get(token, 0) + 1
    return {
        token: math.log((1 + document_count) / (1 + count)) + 1.0
        for token, count in frequencies.items()
    }


def _business_terms(query_tokens: list[str]) -> list[str]:
    """Keep a subject searchable on its own, not as evidence for a more specific need."""
    terms = [
        token
        for token in query_tokens
        if token not in _ACTIONS
        and token not in _GENERIC_TERMS
        and not re.fullmatch(r"v?\d+", token)
    ]
    if set(terms) - _SUBJECTS - _QUALIFIERS:
        terms = [term for term in terms if term not in _QUALIFIERS]
    if set(terms) - _SUBJECTS:
        return [term for term in terms if term not in _SUBJECTS]
    return terms


def _intent_matches(
    fields: dict[str, list[str]], business_terms: list[str]
) -> tuple[list[str], list[str]]:
    """Require evidence in the operation or its named result, never just its inputs."""
    identity = {token for name in _IDENTITY_FIELDS for token in fields[name]}
    results = set(fields["response_model"] + fields["response_fields"]) - _SUBJECTS
    available = (identity | results).difference(fields["framework"], fields["stack"])
    matched: list[str] = []
    expanded: list[str] = []
    for term in business_terms:
        if term in available:
            matched.append(term)
            continue
        for variant in _CONCEPT_VARIANTS.get(term, ()):
            if all(part in available for part in variant):
                matched.append(term)
                expanded.extend(variant)
                break
    return matched, expanded


def _score_interface(
    interface: dict[str, Any],
    fields: dict[str, list[str]],
    query_tokens: list[str],
    business_terms: list[str],
    idf: dict[str, float],
) -> CallableSelectionItem:
    """Bound all supporting hits together to less than one point of the ranking score."""
    direct = 0.0
    supporting = 0.0
    reasons: list[str] = []
    intent_terms, expanded = _intent_matches(fields, business_terms)
    if expanded:
        query_tokens = _dedupe(query_tokens + expanded)
    for field_name, values in fields.items():
        if not values:
            continue
        value_counts = Counter(values)
        matches = [token for token in query_tokens if token in value_counts]
        if not matches:
            continue
        for token in matches:
            term_frequency = value_counts[token] / len(values)
            weight = (1.0 + term_frequency) * idf[token] * _FIELD_WEIGHTS[field_name]
            if field_name in _INTENT_FIELDS and token in intent_terms:
                direct += weight
            else:
                supporting += weight
        reasons.append(f"{field_name} matched: {', '.join(matches)}")
    score = direct + supporting / (1.0 + supporting)
    if intent_terms:
        reasons.insert(0, f"intent: {', '.join(intent_terms)}")
    return CallableSelectionItem(
        interface=interface, score=round(score, 6), reasons=reasons, intent_terms=intent_terms
    )


def select_callable_interfaces(
    interfaces: list[dict[str, Any]],
    need: str,
    *,
    selected_slugs: list[str] | None = None,
    max_interfaces: int = 12,
    selection_source: str = "deterministic",
) -> CallableBundleSelection:
    if max_interfaces < 1:
        raise ValueError("max_interfaces must be at least 1")

    need_summary = " ".join(str(need or "").split())
    by_slug = {_slug(interface): interface for interface in interfaces if _slug(interface)}

    if selected_slugs is not None:
        slugs = _dedupe([str(value).strip() for value in selected_slugs if str(value).strip()])
        if not slugs:
            raise ValueError("selected_slugs must contain at least one non-empty slug")
        items: list[CallableSelectionItem] = []
        for slug in slugs:
            interface = by_slug.get(slug)
            if interface is None:
                raise ValueError(f"unknown callable interface slug: {slug}")
            items.append(
                CallableSelectionItem(
                    interface=interface,
                    score=1.0,
                    reasons=["selected by agent slug"],
                )
            )
        return CallableBundleSelection(
            need_summary=need_summary or "Selected callable interfaces.",
            selection_source=selection_source,
            items=items[:max_interfaces],
        )

    if not need_summary:
        raise ValueError("need must be provided when selected_slugs is empty")

    query_tokens = _dedupe(_query_tokens(need_summary))
    if not query_tokens:
        return CallableBundleSelection(need_summary, selection_source, [])

    business_terms = _business_terms(query_tokens)
    fields_by_interface = [_field_tokens(interface) for interface in interfaces]
    idf = _idf(fields_by_interface)
    scored = [
        _score_interface(interface, fields, query_tokens, business_terms, idf)
        for interface, fields in zip(interfaces, fields_by_interface, strict=True)
    ]
    ranked = [item for item in scored if item.score > 0]
    ranked.sort(
        key=lambda item: (
            -item.score,
            str(item.interface.get("slug") or ""),
        )
    )
    return CallableBundleSelection(
        need_summary=need_summary,
        selection_source=selection_source,
        items=[item for item in ranked if item.intent_terms][:max_interfaces],
        weak_candidates=[item for item in ranked if not item.intent_terms][:max_interfaces],
    )
