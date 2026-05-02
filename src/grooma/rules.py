from __future__ import annotations

from datetime import date, timedelta

from .domain import (
    AttentionBudget,
    DriftWarning,
    Energy,
    GroomingBout,
    LAYER_CONFIGS,
    LayerName,
    Person,
    PlanItem,
    WeeklyPlan,
    days_since,
    effective_rhythm_days,
)

HIGH_MODES = ["walk", "meal", "call", "shared hobby", "visit", "practical help"]
MEDIUM_MODES = ["voice note", "short call", "group invite", "postcard", "celebration"]
LOW_MODES = ["brief text", "meme", "congratulations", "low-pressure note", "context hello"]

REENTRY_TEMPLATES = {
    "honest_short_note": "I thought of you and wanted to say hello. No need to reply quickly; I hope your week has some ease in it.",
    "low_pressure_invitation": "If it would feel good sometime, I would enjoy a short walk/coffee. If not, truly no pressure.",
    "no_demand_update": "A small life update from me, sent with no request attached. I am glad our paths crossed.",
    "closure_option": "I respect if this season is quiet for us. Wishing you well, and no response is needed.",
    "repair": "I have been thinking about my part in what happened. I am sorry. You do not need to respond; I wanted to acknowledge it without pressure.",
}


def capacity_summary(people: list[Person]) -> dict[str, int | bool]:
    counts = {layer.value: 0 for layer in LayerName}
    for person in people:
        counts[person.layer.value] += 1
    counts["inner_over_capacity"] = counts[LayerName.close.value] > LAYER_CONFIGS[LayerName.close].weekly_capacity_hint
    counts["active_over_capacity"] = counts[LayerName.active.value] > LAYER_CONFIGS[LayerName.active].weekly_capacity_hint
    counts["stable_relationships"] = sum(1 for p in people if p.layer not in {LayerName.dormant, LayerName.boundary_needed})
    return counts


def _forced_count(person: Person, bouts: list[GroomingBout]) -> int:
    words = ("forced", "obligatory", "too intense")
    return sum(1 for bout in bouts if bout.person_id == person.id and any(w in bout.outcome.lower() for w in words))


def _recent_high_unreciprocated(person: Person, bouts: list[GroomingBout], today: date) -> int:
    cutoff = today - timedelta(days=90)
    return sum(
        1
        for bout in bouts
        if bout.person_id == person.id
        and bout.date >= cutoff
        and bout.energy_cost == Energy.high
        and not any(word in bout.reciprocity_note.lower() for word in ["mutual", "reciprocal", "they reached", "offered"])
    )


def drift_warnings(people: list[Person], bouts: list[GroomingBout], today: date | None = None) -> list[DriftWarning]:
    today = today or date.today()
    warnings: list[DriftWarning] = []
    for person in people:
        contact_gap = days_since(person.last_meaningful_contact, today)
        shared_gap = days_since(person.last_shared_time, today)
        rhythm = effective_rhythm_days(person)
        if person.layer in {LayerName.close, LayerName.active}:
            if contact_gap is None or contact_gap > rhythm:
                warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind="under-tended close tie", severity="notice", message=f"{person.display_name} has gone beyond the intended rhythm for meaningful contact.", suggested_action="Offer real shared time if possible: a walk, meal, call, or practical help."))
            if shared_gap is None or shared_gap > max(rhythm * 2, 30):
                warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind="shared-time deposit due", severity="gentle", message=f"{person.display_name} may need co-presence rather than another tiny ping.", suggested_action="Choose one bounded shared-time bout instead of a generic reminder."))
        if person.layer in {LayerName.weak_tie, LayerName.context_only} and _recent_high_unreciprocated(person, bouts, today) >= 2:
            warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind="over-managed weak tie", severity="guardrail", message=f"{person.display_name} is a light tie receiving repeated high-intensity attempts without clear reciprocity.", suggested_action="Downshift to a low-pressure signal or pause; do not pull the tie inward by force."))
        if person.layer in {LayerName.dormant, LayerName.repair_needed} or (contact_gap is not None and contact_gap > 180 and person.positive_history):
            kind = "repair re-entry" if person.layer == LayerName.repair_needed else "dormant re-entry candidate"
            warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind=kind, severity="gentle", message=f"{person.display_name} could be approached gently, with no demand for response.", suggested_action=reentry_script(person)))
        if _forced_count(person, bouts) >= 2:
            warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind="forced-contact pause", severity="guardrail", message=f"Two recent notes for {person.display_name} felt forced, obligatory, or too intense.", suggested_action="Pause automation and ask whether the layer, rhythm, or boundary is wrong."))
        if person.layer == LayerName.boundary_needed:
            warnings.append(DriftWarning(person_id=person.id, display_name=person.display_name, kind="boundary guardrail", severity="guardrail", message=f"{person.display_name} is marked boundary-needed.", suggested_action="Prefer pause, group-only contact, or a clear boundary over another intimacy bid."))
    return warnings


def reentry_script(person: Person, tone: str = "honest_short_note") -> str:
    if person.layer == LayerName.repair_needed:
        return REENTRY_TEMPLATES["repair"]
    return REENTRY_TEMPLATES.get(tone, REENTRY_TEMPLATES["honest_short_note"])


def _plan_item_for_warning(warning: DriftWarning) -> tuple[Energy, str, str]:
    if warning.kind in {"under-tended close tie", "shared-time deposit due"}:
        return Energy.high, "walk or call", "A bounded, real shared-time action fits this layer better than a stale ping."
    if "weak" in warning.kind or "boundary" in warning.kind or "forced" in warning.kind:
        return Energy.low, "pause or low-pressure note", "Guardrail: protect consent and energy before increasing contact."
    if "repair" in warning.kind:
        return Energy.medium, "apology note", "Repair works best as accountable and no-pressure."
    return Energy.low, "low-pressure note", "Gentle re-entry should make no demand for a reply."


def weekly_plan(people: list[Person], bouts: list[GroomingBout], budget: AttentionBudget, today: date | None = None) -> WeeklyPlan:
    warnings = drift_warnings(people, bouts, today)
    used_high = used_medium = used_low = 0
    items: list[PlanItem] = []
    seen: set[str] = set()

    def room(energy: Energy) -> bool:
        if energy == Energy.high:
            return used_high < budget.available_high_energy_slots
        if energy == Energy.medium:
            return used_medium < budget.medium_slots
        return used_low < budget.low_energy_slots

    priority = {"under-tended close tie": 0, "shared-time deposit due": 1, "repair re-entry": 2, "dormant re-entry candidate": 3, "over-managed weak tie": 4, "forced-contact pause": 5, "boundary guardrail": 6}
    for warning in sorted(warnings, key=lambda w: priority.get(w.kind, 9)):
        if warning.person_id in seen:
            continue
        energy, mode, why = _plan_item_for_warning(warning)
        if not room(energy):
            if energy == Energy.high and budget.medium_slots > used_medium:
                energy = Energy.medium
                mode = "voice note with an invitation to schedule shared time"
                why = "High-energy slots are full, so this keeps warmth without overbooking."
            elif budget.low_energy_slots > used_low:
                energy = Energy.low
                mode = "low-pressure note"
                why = "Higher-intensity slots are full; avoid allogrooming overload."
            else:
                continue
        if energy == Energy.high:
            used_high += 1
        elif energy == Energy.medium:
            used_medium += 1
        else:
            used_low += 1
        items.append(PlanItem(person_id=warning.person_id, display_name=warning.display_name, energy=energy, mode=mode, why=why, prompt=warning.suggested_action))
        seen.add(warning.person_id)

    # Fill any spare low-energy budget with weak-tie warmth, keeping at least 80% low pressure.
    for person in people:
        if used_low >= budget.low_energy_slots:
            break
        if person.id in seen:
            continue
        if person.layer in {LayerName.warm, LayerName.weak_tie, LayerName.context_only}:
            used_low += 1
            items.append(PlanItem(person_id=person.id, display_name=person.display_name, energy=Energy.low, mode="brief specific note", why="A low-pressure signal keeps an outer-circle tie warm without fake intimacy.", prompt="Send something specific and optional: a meme, congratulations, or 'thought of you' note."))
            seen.add(person.id)

    return WeeklyPlan(budget=budget, used_high=used_high, used_medium=used_medium, used_low=used_low, items=items, warnings=warnings)


def overload_warnings(plan: WeeklyPlan) -> list[str]:
    messages: list[str] = []
    if plan.used_high > plan.budget.available_high_energy_slots:
        messages.append("High-energy plan exceeds declared capacity.")
    if plan.used_medium > plan.budget.medium_slots:
        messages.append("Medium-energy plan exceeds declared capacity.")
    if plan.used_low > plan.budget.low_energy_slots:
        messages.append("Low-energy plan exceeds declared capacity.")
    high_close = [item for item in plan.items if item.energy == Energy.high]
    if len(high_close) > plan.budget.available_high_energy_slots:
        messages.append("Too many intense check-ins can create allogrooming overload.")
    return messages
