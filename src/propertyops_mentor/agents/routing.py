"""Deterministic domain routing hints for clear PropertyOps intents."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Optional


_MODEL_REFERENCE = re.compile(
    r"\b(?=[A-Z0-9-]{6,}\b)(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)"
    r"[A-Z0-9-]+\b"
)
_ERROR_CODE = re.compile(r"\b[A-Z]\d{2,}\b")


def required_source_action(
    question: str,
    prior_actions: Iterable[str] = (),
) -> Optional[str]:
    """Return one required next source for unambiguous domain language.

    This is an application-owned routing hint, not authorization. Every selected
    tool still receives the server-derived TenantScope and validates its input.
    """

    prior = set(prior_actions)
    lowered = question.casefold()
    if (
        "get_relevant_memory" not in prior
        and any(
            phrase in lowered
            for phrase in (
                "saved response preference",
                "use memory",
                "my response preference",
                "my saved preference",
            )
        )
    ):
        return "get_relevant_memory"
    if (
        "search_work_order_history" not in prior
        and any(
            phrase in lowered
            for phrase in (
                "work order",
                "previous incident",
                "previous dishwasher incident",
                "reviewed incident",
                "repair history",
            )
        )
    ):
        return "search_work_order_history"
    if (
        "get_asset_profile" not in prior
        and _MODEL_REFERENCE.search(question) is not None
    ):
        return "get_asset_profile"
    if (
        "search_property_knowledge" not in prior
        and (
            _ERROR_CODE.search(question) is not None
            or any(
                phrase in lowered
                for phrase in (
                    "policy",
                    "manual",
                    "manufacturer instruction",
                    "approved source",
                    "approved guidance",
                    "repair steps",
                    "troubleshoot",
                )
            )
        )
    ):
        return "search_property_knowledge"
    if (
        "get_asset_profile" not in prior
        and any(
            phrase in lowered
            for phrase in (
                "asset",
                "assigned unit",
                "identify the dishwasher",
                "which dishwasher",
            )
        )
    ):
        return "get_asset_profile"
    return None
