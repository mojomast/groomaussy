from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from grooma.domain import AttentionBudget, Energy, GroomingBout, GroomingBoutIn, LayerName, PersonIn, Rhythm, apply_bout_to_person, days_since, effective_rhythm_days, monday_for, person_from_input
from grooma.main import app, get_store
from grooma.rules import capacity_summary, drift_warnings, overload_warnings, reentry_script, weekly_plan
from grooma.storage import LocalStore


@pytest.fixture()
def store(tmp_path):
    s = LocalStore(tmp_path / "state.json")
    s.reset()
    app.dependency_overrides[get_store] = lambda: s
    yield s
    app.dependency_overrides.clear()


@pytest.fixture()
def client(store):
    return TestClient(app)


def make_person(name="Ada", layer=LayerName.warm, days_ago=10, shared_days_ago=None, rhythm=Rhythm.monthly):
    today = date.today()
    return person_from_input(PersonIn(
        display_name=name,
        layer=layer,
        desired_rhythm=rhythm,
        relationship_contexts=["book club"],
        preferred_contact_modes=["walk", "text"],
        last_meaningful_contact=today - timedelta(days=days_ago) if days_ago is not None else None,
        last_shared_time=today - timedelta(days=shared_days_ago) if shared_days_ago is not None else None,
    ))


def test_index_contains_grooma(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Grooma" in response.text
    assert "Local-first" in response.text


def test_layers_endpoint_has_humane_descriptions(client):
    data = client.get("/api/layers").json()
    assert "close" in data
    assert "weak ties" in data["weak-tie"]["humane_description"]


def test_create_and_list_person(client):
    response = client.post("/api/people", json={"display_name": "Mina", "layer": "close", "desired_rhythm": "weekly"})
    assert response.status_code == 201
    person_id = response.json()["id"]
    listed = client.get("/api/people").json()
    assert listed[0]["id"] == person_id
    assert listed[0]["display_name"] == "Mina"


def test_get_missing_person_returns_404(client):
    response = client.get("/api/people/missing")
    assert response.status_code == 404


def test_blank_person_name_rejected(client):
    response = client.post("/api/people", json={"display_name": "   "})
    assert response.status_code == 422


def test_create_bout_updates_contact_dates(client):
    person = client.post("/api/people", json={"display_name": "Jo", "layer": "active"}).json()
    today = date.today().isoformat()
    response = client.post("/api/bouts", json={"person_id": person["id"], "date": today, "mode": "walk", "energy_cost": "high", "shared_time_score": 2})
    assert response.status_code == 201
    fetched = client.get(f"/api/people/{person['id']}").json()
    assert fetched["last_meaningful_contact"] == today
    assert fetched["last_shared_time"] == today


def test_missing_bout_person_404(client):
    response = client.post("/api/bouts", json={"person_id": "nope"})
    assert response.status_code == 404


def test_budget_put_and_get(client):
    payload = {"week_start": "2026-05-04", "available_high_energy_slots": 1, "medium_slots": 2, "low_energy_slots": 3, "travel_capacity": 0}
    assert client.put("/api/budget", json=payload).json()["available_high_energy_slots"] == 1
    assert client.get("/api/budget").json()["low_energy_slots"] == 3


def test_delete_data_resets_store(client):
    client.post("/api/people", json={"display_name": "To Delete"})
    assert client.get("/api/people").json()
    response = client.delete("/api/data")
    assert response.status_code == 204
    assert client.get("/api/people").json() == []


def test_export_contains_privacy_frame(client):
    data = client.get("/api/export").json()
    assert "local JSON only" in data["privacy"]


def test_circle_html_route(client):
    client.post("/api/people", json={"display_name": "Circle Friend", "layer": "warm"})
    response = client.get("/circle")
    assert response.status_code == 200
    assert "Circle Friend" in response.text


def test_review_endpoint_flags_under_tended_close(client):
    old = (date.today() - timedelta(days=60)).isoformat()
    client.post("/api/people", json={"display_name": "Close Pal", "layer": "close", "desired_rhythm": "weekly", "last_meaningful_contact": old})
    review = client.get("/api/review").json()
    assert any(w["kind"] == "under-tended close tie" for w in review["warnings"])
    assert "not leads" in review["wording"]


def test_plan_respects_high_energy_budget(client):
    old = (date.today() - timedelta(days=90)).isoformat()
    for name in ["A", "B", "C"]:
        client.post("/api/people", json={"display_name": name, "layer": "close", "desired_rhythm": "weekly", "last_meaningful_contact": old})
    client.put("/api/budget", json={"week_start": date.today().isoformat(), "available_high_energy_slots": 1, "medium_slots": 0, "low_energy_slots": 0, "travel_capacity": 1})
    plan = client.get("/api/plan").json()
    assert plan["used_high"] <= 1
    assert len(plan["items"]) == 1


def test_reentry_endpoint_returns_no_pressure_script(client):
    person = client.post("/api/people", json={"display_name": "Old Friend", "layer": "dormant"}).json()
    data = client.get(f"/api/reentry/{person['id']}").json()
    assert "No need" in data["script"] or "no pressure" in data["script"].lower()
    assert "No need to respond" in data["no_pressure_close"]


def test_effective_rhythm_uses_stricter_layer_limit():
    p = make_person(layer=LayerName.close, rhythm=Rhythm.seasonal)
    assert effective_rhythm_days(p) == 14


def test_days_since_none_is_none():
    assert days_since(None) is None


def test_apply_bout_to_person_updates_shared_time_only_when_score_positive():
    p = make_person(days_ago=30, shared_days_ago=30)
    bout = GroomingBout(person_id=p.id, date=date.today(), shared_time_score=0, energy_cost=Energy.low)
    updated = apply_bout_to_person(p, bout)
    assert updated.last_meaningful_contact == date.today()
    assert updated.last_shared_time == p.last_shared_time


def test_close_tie_without_shared_time_gets_warning():
    p = make_person(layer=LayerName.close, days_ago=5, shared_days_ago=80)
    warnings = drift_warnings([p], [])
    assert any(w.kind == "shared-time deposit due" for w in warnings)


def test_weak_tie_high_unreciprocated_gets_guardrail():
    p = make_person(layer=LayerName.weak_tie, days_ago=5)
    bouts = [GroomingBout(person_id=p.id, date=date.today() - timedelta(days=day), energy_cost=Energy.high, reciprocity_note="no response") for day in (1, 10)]
    warnings = drift_warnings([p], bouts)
    assert any(w.kind == "over-managed weak tie" and w.severity == "guardrail" for w in warnings)


def test_forced_outcomes_pause_automation():
    p = make_person(layer=LayerName.warm)
    bouts = [GroomingBout(person_id=p.id, outcome="felt forced"), GroomingBout(person_id=p.id, outcome="too intense")]
    warnings = drift_warnings([p], bouts)
    assert any(w.kind == "forced-contact pause" for w in warnings)


def test_boundary_needed_always_warns():
    p = make_person(layer=LayerName.boundary_needed)
    warnings = drift_warnings([p], [])
    assert any(w.kind == "boundary guardrail" for w in warnings)


def test_dormant_positive_history_reentry_candidate():
    p = make_person(layer=LayerName.dormant, days_ago=400)
    warnings = drift_warnings([p], [])
    assert any("re-entry" in w.kind for w in warnings)


def test_repair_script_is_accountable():
    p = make_person(layer=LayerName.repair_needed)
    assert "sorry" in reentry_script(p).lower()
    assert "do not need to respond" in reentry_script(p).lower()


def test_capacity_summary_flags_inner_over_capacity():
    people = [make_person(str(i), layer=LayerName.close) for i in range(6)]
    summary = capacity_summary(people)
    assert summary["close"] == 6
    assert summary["inner_over_capacity"] is True


def test_weekly_plan_fills_outer_ties_with_low_pressure():
    people = [make_person("Warm", layer=LayerName.warm), make_person("Weak", layer=LayerName.weak_tie)]
    plan = weekly_plan(people, [], AttentionBudget(available_high_energy_slots=0, medium_slots=0, low_energy_slots=4))
    assert plan.used_low == 2
    assert all(item.energy == Energy.low for item in plan.items)
    assert all("low-pressure" in item.why for item in plan.items)


def test_overload_warnings_empty_for_generated_plan():
    p = make_person(layer=LayerName.close, days_ago=90)
    plan = weekly_plan([p], [], AttentionBudget(available_high_energy_slots=1, medium_slots=1, low_energy_slots=1))
    assert overload_warnings(plan) == []


def test_monday_for_returns_week_start():
    assert monday_for(date(2026, 5, 6)).isoformat() == "2026-05-04"


def test_store_persists_json(tmp_path):
    path = tmp_path / "state.json"
    s = LocalStore(path)
    person = make_person("Persisted")
    s.add_person(person)
    s2 = LocalStore(path)
    assert s2.get_person(person.id).display_name == "Persisted"


def test_grooming_bout_model_defaults_today():
    p = make_person()
    bout = GroomingBoutIn(person_id=p.id)
    assert bout.date == date.today()
    assert bout.energy_cost == Energy.low
