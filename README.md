# Grooma

Grooma is a local-first Python FastAPI web app for Dunbar-aware friendship maintenance. It helps a person allocate limited social attention across close friends, active friends, warm ties, weak ties, context-only relationships, dormant relationships, repair-needed ties, and boundary-needed ties.

The app deliberately avoids CRM, growth-hacking, romance coaching, surveillance, and social-media import language. It treats a suggested contact as an invitation, never as an obligation.

## What it does

Core MVP instruments:

1. **Dunbar circle map** — store people with a friendship layer, desired rhythm, contact modes, consent notes, boundary notes, and last meaningful/shared-time contact dates.
2. **Attention budget** — declare weekly high-, medium-, and low-energy social capacity plus travel capacity.
3. **Drift and guardrail review** — detect under-tended close ties, shared-time gaps, over-managed weak ties, dormant/re-entry candidates, forced-contact patterns, and boundary-needed relationships.
4. **Weekly social-grooming plan** — propose a bounded menu of high/medium/low energy actions that never exceeds the declared budget and prioritizes close-support ties before outer-circle maintenance.
5. **Re-entry scripts** — generate gentle, no-pressure notes for dormant ties and accountable repair notes for repair-needed relationships.
6. **Local export/delete** — inspect or clear the local JSON state.

## Privacy and local-first framing

Grooma uses local JSON storage by default at:

```text
~/.local/share/grooma/state.json
```

It does **not** scrape social media, upload contacts, perform location tracking, call an LLM, sync to a cloud service, or score people as leads. If you deploy it on a networked server, protect the process and storage path as you would any private journal.

## Install

From the project directory:

```bash
cd ~/builds/grooma
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
```

## Run

```bash
grooma
# or
uvicorn grooma.main:app --reload
```

Open <http://127.0.0.1:8000/>.

## API examples

Create a person:

```bash
curl -X POST http://127.0.0.1:8000/api/people \
  -H 'Content-Type: application/json' \
  -d '{
    "display_name": "Mina",
    "relationship_contexts": ["old neighbor", "mutual aid"],
    "layer": "warm",
    "desired_rhythm": "monthly",
    "preferred_contact_modes": ["walk", "text"],
    "last_meaningful_contact": "2026-04-01",
    "last_shared_time": "2026-02-12",
    "consent_notes": "Prefers texts before calls",
    "boundary_notes": "Avoid late evenings"
  }'
```

Set a weekly attention budget:

```bash
curl -X PUT http://127.0.0.1:8000/api/budget \
  -H 'Content-Type: application/json' \
  -d '{
    "week_start": "2026-05-04",
    "available_high_energy_slots": 2,
    "medium_slots": 4,
    "low_energy_slots": 8,
    "travel_capacity": 1
  }'
```

Log a grooming bout:

```bash
curl -X POST http://127.0.0.1:8000/api/bouts \
  -H 'Content-Type: application/json' \
  -d '{
    "person_id": "PERSON_ID_HERE",
    "date": "2026-05-05",
    "mode": "walk",
    "duration_band": "long",
    "energy_cost": "high",
    "shared_time_score": 3,
    "reciprocity_note": "mutual; they suggested next time",
    "outcome": "felt connected"
  }'
```

Review drift warnings and guardrails:

```bash
curl http://127.0.0.1:8000/api/review
```

Generate a weekly plan:

```bash
curl http://127.0.0.1:8000/api/plan
```

Get a re-entry card:

```bash
curl http://127.0.0.1:8000/api/reentry/PERSON_ID_HERE
```

Export or delete local data:

```bash
curl http://127.0.0.1:8000/api/export
curl -X DELETE http://127.0.0.1:8000/api/data
```

## Relationship layers

- **close**: inner-circle trusted relationships that need real shared time.
- **active**: recurring friends who deserve warmth without urgency.
- **warm**: fond ties maintained with modest, specific signals.
- **weak-tie**: low-pressure connections that matter without demanding intimacy.
- **context-only**: friendly in shared settings; no manufactured closeness.
- **dormant**: quiet ties where a gentle re-entry note may or may not be welcome.
- **repair-needed**: slow, accountable contact that leaves room for no response.
- **boundary-needed**: less contact, clearer boundaries, or group-only contact may be the caring move.

## Tests

```bash
cd ~/builds/grooma
. .venv/bin/activate
pytest tests/ -q
```

The test suite covers domain rules, storage, and FastAPI endpoints including HTML routes, JSON APIs, budget limits, local export/delete, drift warnings, re-entry scripts, and overload guardrails.

## Development notes

- Package code lives under `src/grooma/`.
- `grooma.domain` contains Pydantic models and layer/rhythm definitions.
- `grooma.rules` contains Dunbar capacity summaries, drift rules, re-entry templates, and weekly planning.
- `grooma.storage` contains the JSON-backed local store.
- `grooma.main` exposes the FastAPI app, HTML UI, and JSON API.
