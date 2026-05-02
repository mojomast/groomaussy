from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .domain import AttentionBudget, GroomingBout, GroomingBoutIn, LAYER_CONFIGS, Person, PersonIn, person_from_input
from .rules import capacity_summary, drift_warnings, overload_warnings, reentry_script, weekly_plan
from .storage import LocalStore

app = FastAPI(
    title="Grooma",
    description="Local-first Dunbar social-grooming planner for friendship maintenance circles.",
    version="0.1.0",
)
_store = LocalStore()


def get_store() -> LocalStore:
    return _store


def _html_shell(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang='en'>
<head>
  <meta charset='utf-8'>
  <meta name='viewport' content='width=device-width, initial-scale=1'>
  <title>{escape(title)} · Grooma</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f8f5ef; color: #27221c; }}
    header, main {{ max-width: 1060px; margin: auto; padding: 1.2rem; }}
    header {{ background: #3f5f53; color: white; max-width: none; }}
    header div {{ max-width: 1060px; margin: auto; }}
    a {{ color: #275d70; }} .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 1rem; }}
    .card {{ background: white; border: 1px solid #e4dacb; border-radius: 16px; padding: 1rem; box-shadow: 0 1px 2px #0001; }}
    .pill {{ display: inline-block; border-radius: 999px; padding: .2rem .55rem; background: #e7efe9; margin: .1rem; font-size: .86rem; }}
    code, pre {{ background: #eee5d8; border-radius: 8px; padding: .2rem .35rem; }}
    .warning {{ border-left: 5px solid #b46a3c; }} .guardrail {{ border-left: 5px solid #9b3d3d; }}
    input, select, textarea {{ width: 100%; padding: .5rem; margin: .2rem 0 .7rem; border: 1px solid #cfc4b4; border-radius: 8px; }}
    button {{ background: #3f5f53; color: white; border: 0; border-radius: 8px; padding: .65rem 1rem; }}
  </style>
</head>
<body><header><div><h1>Grooma</h1><p>Dunbar-aware friendship maintenance without CRM language, scraping, or guilt.</p></div></header><main>{body}</main></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index(store: LocalStore = Depends(get_store)) -> HTMLResponse:
    people = store.list_people()
    plan = weekly_plan(people, store.list_bouts(), store.budget)
    cards = "".join(
        f"<section class='card'><h3>{escape(p.display_name)}</h3><p><span class='pill'>{p.layer.value}</span> <span class='pill'>{p.desired_rhythm.value}</span></p><p>{escape(', '.join(p.relationship_contexts) or 'private context')}</p></section>"
        for p in people
    ) or "<p>No circle entries yet. Add people through the JSON API or the local form below.</p>"
    warnings = "".join(
        f"<section class='card {'guardrail' if w.severity == 'guardrail' else 'warning'}'><h3>{escape(w.kind)}</h3><p><strong>{escape(w.display_name)}</strong>: {escape(w.message)}</p><p>{escape(w.suggested_action)}</p></section>"
        for w in plan.warnings
    ) or "<p>No drift warnings right now.</p>"
    body = f"""
    <section class='card'><h2>Local-first circle map</h2><p>Grooma stores your data locally and treats attention as a humane budget, not a sales funnel. Stable ties: {capacity_summary(people).get('stable_relationships', 0)}.</p></section>
    <div class='grid'><section><h2>People</h2>{cards}</section><section><h2>Weekly plan</h2><div class='card'><p>High {plan.used_high}/{plan.budget.available_high_energy_slots}; Medium {plan.used_medium}/{plan.budget.medium_slots}; Low {plan.used_low}/{plan.budget.low_energy_slots}</p><ul>{''.join(f'<li>{escape(i.display_name)} — {escape(i.mode)} ({i.energy.value})</li>' for i in plan.items)}</ul></div><h2>Drift & guardrails</h2>{warnings}</section></div>
    <section class='card'><h2>Quick API</h2><pre>POST /api/people\nPOST /api/bouts\nPUT /api/budget\nGET /api/review\nGET /api/plan\nGET /api/export</pre></section>
    """
    return HTMLResponse(_html_shell("Home", body))


@app.get("/circle", response_class=HTMLResponse)
def circle(store: LocalStore = Depends(get_store)) -> HTMLResponse:
    groups: dict[str, list[Person]] = {}
    for person in store.list_people():
        groups.setdefault(person.layer.value, []).append(person)
    body = "<h2>Friendship circles</h2>" + "".join(
        f"<section class='card'><h3>{escape(layer)}</h3><p>{escape(LAYER_CONFIGS[next(k for k in LAYER_CONFIGS if k.value == layer)].humane_description)}</p><ul>{''.join(f'<li>{escape(p.display_name)}</li>' for p in persons)}</ul></section>"
        for layer, persons in groups.items()
    )
    return HTMLResponse(_html_shell("Circle", body))


@app.get("/api/layers")
def api_layers() -> dict:
    return {layer.value: config.model_dump(mode="json") for layer, config in LAYER_CONFIGS.items()}


@app.get("/api/people", response_model=list[Person])
def list_people(store: LocalStore = Depends(get_store)) -> list[Person]:
    return store.list_people()


@app.post("/api/people", response_model=Person, status_code=201)
def create_person(person_in: PersonIn, store: LocalStore = Depends(get_store)) -> Person:
    return store.add_person(person_from_input(person_in))


@app.get("/api/people/{person_id}", response_model=Person)
def get_person(person_id: str, store: LocalStore = Depends(get_store)) -> Person:
    person = store.get_person(person_id)
    if not person:
        raise HTTPException(404, "No circle entry with that id")
    return person


@app.post("/api/bouts", response_model=GroomingBout, status_code=201)
def create_bout(bout_in: GroomingBoutIn, store: LocalStore = Depends(get_store)) -> GroomingBout:
    try:
        return store.add_bout(GroomingBout(**bout_in.model_dump()))
    except KeyError:
        raise HTTPException(404, "No circle entry with that id") from None


@app.get("/api/bouts", response_model=list[GroomingBout])
def list_bouts(store: LocalStore = Depends(get_store)) -> list[GroomingBout]:
    return store.list_bouts()


@app.get("/api/budget", response_model=AttentionBudget)
def get_budget(store: LocalStore = Depends(get_store)) -> AttentionBudget:
    return store.budget


@app.put("/api/budget", response_model=AttentionBudget)
def put_budget(budget: AttentionBudget, store: LocalStore = Depends(get_store)) -> AttentionBudget:
    return store.set_budget(budget)


@app.get("/api/review")
def review(store: LocalStore = Depends(get_store)) -> dict:
    people = store.list_people()
    warnings = drift_warnings(people, store.list_bouts())
    return {"capacity": capacity_summary(people), "warnings": [w.model_dump(mode="json") for w in warnings], "wording": "friends are people, not leads; suggestions are invitations, not obligations"}


@app.get("/api/plan")
def plan(store: LocalStore = Depends(get_store)) -> dict:
    plan_obj = weekly_plan(store.list_people(), store.list_bouts(), store.budget)
    return {**plan_obj.model_dump(mode="json"), "overload_warnings": overload_warnings(plan_obj)}


@app.get("/api/reentry/{person_id}")
def reentry(person_id: str, tone: str = "honest_short_note", store: LocalStore = Depends(get_store)) -> dict:
    person = store.get_person(person_id)
    if not person:
        raise HTTPException(404, "No circle entry with that id")
    return {"person_id": person.id, "display_name": person.display_name, "script": reentry_script(person, tone), "no_pressure_close": "No need to respond; wishing you well."}


@app.get("/api/export")
def export(store: LocalStore = Depends(get_store)) -> dict:
    return store.export_data()


@app.delete("/api/data", status_code=204)
def delete_data(store: LocalStore = Depends(get_store)) -> None:
    store.reset()
    return None


def cli() -> None:
    import uvicorn

    uvicorn.run("grooma.main:app", host="127.0.0.1", port=8000, reload=False)
