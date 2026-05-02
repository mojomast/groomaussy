from __future__ import annotations

import datetime as dt
from enum import Enum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


class LayerName(str, Enum):
    close = "close"
    active = "active"
    warm = "warm"
    weak_tie = "weak-tie"
    context_only = "context-only"
    dormant = "dormant"
    repair_needed = "repair-needed"
    boundary_needed = "boundary-needed"


class Rhythm(str, Enum):
    weekly = "weekly"
    monthly = "monthly"
    seasonal = "seasonal"
    event_based = "event-based"
    opportunistic = "opportunistic"
    no_active = "no active maintenance"


class Energy(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class DurationBand(str, Enum):
    quick = "quick"
    short = "short"
    long = "long"


class LayerConfig(BaseModel):
    layer_name: LayerName
    target_rhythm_days: int
    max_intensity: Energy
    privacy_level: str
    weekly_capacity_hint: int
    humane_description: str
    allowed_grooming_modes: list[str]


LAYER_CONFIGS: dict[LayerName, LayerConfig] = {
    LayerName.close: LayerConfig(layer_name=LayerName.close, target_rhythm_days=14, max_intensity=Energy.high, privacy_level="private", weekly_capacity_hint=5, humane_description="inner circle: trusted people who deserve real shared time when life allows", allowed_grooming_modes=["call", "walk", "meal", "shared hobby", "practical help", "voice note", "visit"]),
    LayerName.active: LayerConfig(layer_name=LayerName.active, target_rhythm_days=30, max_intensity=Energy.high, privacy_level="private", weekly_capacity_hint=15, humane_description="active friends: recurring warmth without making every contact urgent", allowed_grooming_modes=["call", "text", "voice note", "walk", "meal", "group invite", "shared hobby"]),
    LayerName.warm: LayerConfig(layer_name=LayerName.warm, target_rhythm_days=75, max_intensity=Energy.medium, privacy_level="private", weekly_capacity_hint=50, humane_description="warm circle: fond ties kept alive with modest, specific signals", allowed_grooming_modes=["text", "postcard", "meme", "group invite", "celebration", "short call"]),
    LayerName.weak_tie: LayerConfig(layer_name=LayerName.weak_tie, target_rhythm_days=120, max_intensity=Energy.low, privacy_level="minimal", weekly_capacity_hint=150, humane_description="weak ties: low-pressure connections that matter without demanding intimacy", allowed_grooming_modes=["meme", "event invite", "brief text", "practical exchange", "congratulations"]),
    LayerName.context_only: LayerConfig(layer_name=LayerName.context_only, target_rhythm_days=180, max_intensity=Energy.low, privacy_level="minimal", weekly_capacity_hint=500, humane_description="context-only: friendly in shared settings; no need to manufacture closeness", allowed_grooming_modes=["context hello", "group invite", "practical exchange"]),
    LayerName.dormant: LayerConfig(layer_name=LayerName.dormant, target_rhythm_days=365, max_intensity=Energy.low, privacy_level="minimal", weekly_capacity_hint=999, humane_description="dormant: a quiet tie that may or may not welcome gentle re-entry", allowed_grooming_modes=["low-pressure note", "no-demand update", "closure option"]),
    LayerName.repair_needed: LayerConfig(layer_name=LayerName.repair_needed, target_rhythm_days=60, max_intensity=Energy.medium, privacy_level="sensitive", weekly_capacity_hint=10, humane_description="repair-needed: move slowly, take responsibility, and leave room for no response", allowed_grooming_modes=["apology", "low-pressure note", "boundary-respecting check-in"]),
    LayerName.boundary_needed: LayerConfig(layer_name=LayerName.boundary_needed, target_rhythm_days=180, max_intensity=Energy.low, privacy_level="sensitive", weekly_capacity_hint=10, humane_description="boundary-needed: protect energy and consent; less contact may be the caring move", allowed_grooming_modes=["pause", "clear boundary", "group-only contact"]),
}

RHYTHM_DAYS = {
    Rhythm.weekly: 7,
    Rhythm.monthly: 30,
    Rhythm.seasonal: 90,
    Rhythm.event_based: 120,
    Rhythm.opportunistic: 180,
    Rhythm.no_active: 9999,
}


class PersonIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    relationship_contexts: list[str] = Field(default_factory=list)
    layer: LayerName = LayerName.warm
    desired_rhythm: Rhythm = Rhythm.monthly
    consent_notes: str = ""
    boundary_notes: str = ""
    preferred_contact_modes: list[str] = Field(default_factory=list)
    last_meaningful_contact: dt.date | None = None
    last_shared_time: dt.date | None = None
    positive_history: bool = True

    @field_validator("display_name")
    @classmethod
    def no_crm_words(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("display_name must not be blank")
        return value


class Person(PersonIn):
    id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.UTC))


class GroomingBoutIn(BaseModel):
    person_id: str
    date: dt.date = Field(default_factory=dt.date.today)
    mode: str = "text"
    duration_band: DurationBand = DurationBand.quick
    energy_cost: Energy = Energy.low
    shared_time_score: int = Field(default=0, ge=0, le=3)
    reciprocity_note: str = ""
    outcome: str = "felt connected"


class GroomingBout(GroomingBoutIn):
    id: str = Field(default_factory=lambda: str(uuid4()))


class AttentionBudget(BaseModel):
    week_start: dt.date = Field(default_factory=dt.date.today)
    available_high_energy_slots: int = Field(default=2, ge=0, le=40)
    medium_slots: int = Field(default=4, ge=0, le=80)
    low_energy_slots: int = Field(default=8, ge=0, le=200)
    travel_capacity: int = Field(default=1, ge=0, le=40)


class DriftWarning(BaseModel):
    person_id: str
    display_name: str
    kind: str
    severity: Literal["gentle", "notice", "guardrail"]
    message: str
    suggested_action: str


class PlanItem(BaseModel):
    person_id: str
    display_name: str
    energy: Energy
    mode: str
    why: str
    prompt: str


class WeeklyPlan(BaseModel):
    budget: AttentionBudget
    used_high: int
    used_medium: int
    used_low: int
    items: list[PlanItem]
    warnings: list[DriftWarning]


def effective_rhythm_days(person: Person) -> int:
    return min(RHYTHM_DAYS[person.desired_rhythm], LAYER_CONFIGS[person.layer].target_rhythm_days)


def days_since(value: dt.date | None, today: dt.date | None = None) -> int | None:
    if value is None:
        return None
    today = today or dt.date.today()
    return (today - value).days


def person_from_input(data: PersonIn) -> Person:
    return Person(**data.model_dump())


def apply_bout_to_person(person: Person, bout: GroomingBout) -> Person:
    data = person.model_dump()
    if data["last_meaningful_contact"] is None or bout.date > data["last_meaningful_contact"]:
        data["last_meaningful_contact"] = bout.date
    if bout.shared_time_score > 0 and (data["last_shared_time"] is None or bout.date > data["last_shared_time"]):
        data["last_shared_time"] = bout.date
    return Person(**data)


def monday_for(day: dt.date | None = None) -> dt.date:
    day = day or dt.date.today()
    return day - dt.timedelta(days=day.weekday())
