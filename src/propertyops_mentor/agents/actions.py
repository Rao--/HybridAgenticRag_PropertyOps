"""Structured terminal actions available to the model."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FinishAnswerInput(BaseModel):
    """Finish with an evidence-backed answer and explicit chunk citations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: str = Field(min_length=1, max_length=4000)
    citation_chunk_ids: tuple[str, ...] = Field(default=(), max_length=10)

    @field_validator("answer")
    @classmethod
    def normalize_answer(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("answer must not be blank")
        return cleaned


class AskClarificationInput(BaseModel):
    """Ask one concise question when a required identifier is missing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question must not be blank")
        return cleaned


class AbstainInput(BaseModel):
    """Stop without an answer when approved evidence is insufficient."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason_code: Literal[
        "insufficient_evidence",
        "not_found",
        "unsupported_request",
    ]


class EscalateInput(BaseModel):
    """Stop and request human/system intervention for a bounded reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason_code: Literal[
        "tool_failure",
        "model_failure",
        "safety_boundary",
        "timeout",
    ]


TERMINAL_ACTION_MODELS = {
    "finish_answer": FinishAnswerInput,
    "ask_clarification": AskClarificationInput,
    "abstain": AbstainInput,
    "escalate": EscalateInput,
}

TERMINAL_ACTION_DESCRIPTIONS = {
    "finish_answer": "Return an answer only after collecting supporting evidence.",
    "ask_clarification": "Ask for one missing identifier or necessary detail.",
    "abstain": "Stop when approved evidence cannot support an answer.",
    "escalate": "Stop when a tool, model, timeout, or safety boundary needs review.",
}


def terminal_action_definitions() -> list[dict[str, object]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": TERMINAL_ACTION_DESCRIPTIONS[name],
                "parameters": model.model_json_schema(),
            },
        }
        for name, model in TERMINAL_ACTION_MODELS.items()
    ]
