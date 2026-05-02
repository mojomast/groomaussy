from __future__ import annotations

import json
from pathlib import Path
from threading import Lock

from .domain import AttentionBudget, GroomingBout, Person, apply_bout_to_person, monday_for


class LocalStore:
    """Tiny JSON-backed store. It is local-first by design and easy to reset in tests."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path).expanduser() if path else Path.home() / ".local" / "share" / "grooma" / "state.json"
        self._lock = Lock()
        self.people: dict[str, Person] = {}
        self.bouts: dict[str, GroomingBout] = {}
        self.budget = AttentionBudget(week_start=monday_for())
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text())
        self.people = {item["id"]: Person(**item) for item in data.get("people", [])}
        self.bouts = {item["id"]: GroomingBout(**item) for item in data.get("bouts", [])}
        if data.get("budget"):
            self.budget = AttentionBudget(**data["budget"])

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = self.export_data()
        self.path.write_text(json.dumps(payload, indent=2, default=str))

    def export_data(self) -> dict:
        return {
            "people": [p.model_dump(mode="json") for p in self.people.values()],
            "bouts": [b.model_dump(mode="json") for b in self.bouts.values()],
            "budget": self.budget.model_dump(mode="json"),
            "privacy": "local JSON only; no social account import, tracking, or cloud sync",
        }

    def reset(self) -> None:
        with self._lock:
            self.people = {}
            self.bouts = {}
            self.budget = AttentionBudget(week_start=monday_for())
            self.save()

    def add_person(self, person: Person) -> Person:
        with self._lock:
            self.people[person.id] = person
            self.save()
        return person

    def get_person(self, person_id: str) -> Person | None:
        return self.people.get(person_id)

    def list_people(self) -> list[Person]:
        return list(self.people.values())

    def add_bout(self, bout: GroomingBout) -> GroomingBout:
        with self._lock:
            if bout.person_id not in self.people:
                raise KeyError(bout.person_id)
            self.bouts[bout.id] = bout
            self.people[bout.person_id] = apply_bout_to_person(self.people[bout.person_id], bout)
            self.save()
        return bout

    def list_bouts(self) -> list[GroomingBout]:
        return list(self.bouts.values())

    def set_budget(self, budget: AttentionBudget) -> AttentionBudget:
        with self._lock:
            self.budget = budget
            self.save()
        return budget
