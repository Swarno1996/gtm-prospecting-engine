<p align="center">
  <img src="docs/assets/thirteen-locks.jpg" alt="The thirteen locks: the order of checks in a prospecting run drawn as a hand-inked canal. Nine free gates come first; the water turns red at gate ten, the waterfall reveal, where credits are spent; skipped accounts leave by spillways into a skip pond where every skip is logged and none is charged" width="100%" />
</p>

# GTM prospecting engine

Outbound prospecting as Python code, orchestrated from n8n or Langdock. An account list goes in. Scored accounts, deduplicated CRM records, enriched contacts, SDR call tasks, a loaded dialer and call outcomes written back to the CRM come out.

```mermaid
flowchart LR
    S[Account source<br/>CSV, JSON, Clay export] --> I[ICP fit +<br/>signal score]
    I --> G{Cooldown,<br/>suppression,<br/>CRM check}
    G -->|customer, open deal,<br/>opted out| X[Skip, logged]
    G -->|new or<br/>open account| P[People preview<br/>no credits]
    P --> W[Waterfall reveal<br/>Cognism then Lusha<br/>phone validated]
    W --> C[CRM: company,<br/>contacts, call tasks]
    C --> D[Dialer<br/>tier A only]
    D --> O[Call outcome<br/>back to CRM]
    O --> C
    C --> L[(Run ledger)]
    X --> L
```

```mermaid
flowchart LR
    N[n8n<br/>schedules, webhooks,<br/>alerts] -->|HTTP| E[Python engine<br/>gtm serve]
    LD[Langdock<br/>schedules, forms,<br/>agents] -->|HTTP| E
    E -->|completion API| LD
    E --> H[HubSpot]
    E --> P[Cognism, Lusha, Clay]
    E --> DF[Dialfire]
```

```mermaid
sequenceDiagram
    autonumber
    participant N as n8n (schedule)
    participant E as Engine (gtm serve)
    participant P as Cognism, Lusha
    participant H as HubSpot
    participant D as Dialfire
    N->>E: POST /prospect
    E->>H: company by domain, then name
    E->>P: people preview (free)
    E->>P: reveal (credits, waterfall)
    E->>H: company, contacts, SDR call tasks
    E->>D: load tier A contacts
    E-->>N: run summary, ALERT if nothing created
    D->>N: webhook: call result
    N->>E: POST /call-outcome (contract checked)
    E->>H: close task, note, next step
```

The engine holds the logic and is tested. n8n and Langdock are two ways to run it on a schedule, react to webhooks and alert people, so a RevOps team can see and change the orchestration without touching the code.

I built and ran flows like these as a GTM Engineer. This repo is a clean reference implementation of the pattern. It runs out of the box on synthetic data and contains no employer code, data or configuration.

## Run it in two minutes

```bash
git clone https://github.com/Swarno1996/gtm-prospecting-engine
cd gtm-prospecting-engine
pip install -r requirements.txt

python -m gtm list                      # rank the accounts by ICP fit and signals
python -m gtm prospect --dry-run        # show the plan, write nothing, spend nothing
python -m gtm prospect --push-dialer    # run it
python -m gtm prospect --push-dialer    # run it again: nothing is duplicated
python -m gtm lookup hansa-fracht.example
python -m gtm report
```

No API keys are needed. Mock mode uses a JSON file as the CRM, two fixture backed data providers and a file as the dialer. `python -m gtm reset` clears the local state.

## What a run looks like

```
Mode: providers mock_cognism,mock_lusha, crm mock, dialer mock
Run d1ac78a0: 14 sourced, 3 outside ICP hard filters
  A  87.2  Hansa Fracht Logistik GmbH         created_company: Lena Hartmann via cognism, Tobias Kern via lusha
  A  78.0  Helvetia Logistics AG              created_company: Reto Baumann via lusha
  A  76.7  OptOut Logistik AG                 skipped_suppressed
  A  74.1  Westfalen Transport GmbH           no_callable_contact  (dropped: Dirk Schulte no_valid_phone)
  A  65.8  Alpenwerk Maschinenbau GmbH        added_to_existing_company: Florian Gruber via cognism
  B  60.7  Rheintal Grosshandel KG            created_company: Stefan Brandt via cognism
  B  60.0  Main Logistik GmbH & Co. KG        created_company: Paul Richter via cognism
  B  51.0  Donau Fertigung AG                 skipped_customer_or_open_deal
  B  49.3  Spree Handel GmbH                  created_company: Aylin Demir via cognism  (dropped: Jonas Brandt email_already_in_crm)
  B  46.0  Nordlicht Retail SE                skipped_customer_or_open_deal
  C  27.0  Baltic Software GmbH               below_tier
Credits spent: 11
  cognism: 8 reveals, 6 valid phone, 2 bad phone, 0 no phone
  lusha: 3 reveals, 2 valid phone, 1 bad phone, 0 no phone
```

The fixtures are built so that every branch fires once. Each line above is a case that goes wrong in a manual process:

| Case | What the engine does |
|---|---|
| Account is already a customer | Skips it. Customers are never cold called. |
| Account is in the CRM under a different domain | Matches on the normalized company name and finds the open deal. |
| Account exists and one persona is already a contact | Reveals only the missing persona and keeps the existing owner. |
| First provider returns a malformed phone number | Falls through to the next provider and records which source won. |
| No provider has a valid number | Creates nothing. An SDR task without a number is waste. |
| Contact email already exists in the CRM | Drops the contact instead of creating a duplicate. |
| Domain is on the suppression list | Skips before any credit is spent. |
| Same list is run twice | Second run changes nothing and costs nothing. |

## The seven flows

| Command | Flow | Module |
|---|---|---|
| `gtm lookup <domain or name>` | Pull up an account in the CRM: stage, owner, contacts with ids, open tasks | `gtm/flows/crm_lookup.py` |
| `gtm list` | Score and rank an account list by ICP fit and buying signals, export CSV | `gtm/flows/build_list.py` |
| `gtm prospect` | Full run: dedupe, reveal, write to CRM, create and assign SDR call tasks | `gtm/flows/prospect.py` |
| `gtm dialer-sync` | Load callable contacts from earlier runs into the dialer, exactly once | `gtm/flows/dialer_sync.py` |
| `gtm call-outcome <contact> <outcome>` | Write a call result back: close the task, log a note, schedule the next step | `gtm/flows/call_outcome.py` |
| `gtm call-brief <contact>` | One screen call prep: why this account, who the person is, earlier calls, opener and questions | `gtm/flows/call_brief.py` |
| `gtm report` | Funnel numbers from the run ledger: outcomes, drops, phone source mix | `gtm/flows/report.py` |

### Call outcomes

```mermaid
stateDiagram-v2
    [*] --> CallTask: contact created with a call task
    CallTask --> MeetingBooked: meeting_booked
    CallTask --> Unqualified: not_interested
    CallTask --> CallTask: no_answer (retry next business day, max 3)
    CallTask --> CallTask: callback (task at the asked time)
    CallTask --> FindNumber: wrong_number (phone cleared)
    CallTask --> Suppressed: do_not_call (phone cleared, email suppressed)
    CallTask --> Attempted: third no_answer
    MeetingBooked --> [*]
    Unqualified --> [*]
    Suppressed --> [*]
```

| Outcome | What the CRM gets |
|---|---|
| `meeting_booked` | Task closed, lead status OPEN_DEAL, high priority prep task for the meeting |
| `not_interested` | Task closed, lead status UNQUALIFIED, nothing scheduled |
| `no_answer` | Task closed, retry next business day, sequence stops after 3 attempts |
| `callback` | Task closed, new task at the time the prospect asked for |
| `wrong_number` | Task closed, phone cleared, task to find a new number |
| `do_not_call` | Task closed, phone cleared, email suppressed for every future run |

Every outcome logs a note on the contact. A repeated `call_id` is ignored, so a dialer that retries its webhook does not create duplicate tasks.

```bash
python -m gtm lookup hansa-fracht.example         # contact ids are shown in brackets
python -m gtm call-brief ct-9002
python -m gtm call-outcome ct-9002 no_answer --call-id c1
python -m gtm call-outcome ct-9002 callback --callback-at 2026-12-01T10:00:00+01:00
```

## n8n and Langdock

`python -m gtm serve` starts a small HTTP server (standard library only) that both tools call with their HTTP Request node. Set `GTM_SERVER_SECRET`; callers send it as `X-GTM-Secret`.

| Endpoint | Used by |
|---|---|
| `POST /prospect` | n8n 01, Langdock L1 |
| `POST /call-outcome` | n8n 02 (Dialfire webhook), Langdock L3 (call notes triage) |
| `GET /call-brief?contact_id=` | Langdock L2 (SDR form) |
| `GET /report` | n8n 03 (daily digest) |
| `GET /lookup?q=`, `POST /dialer-sync`, `GET /health` | any |

**n8n** ([`n8n/`](n8n/README.md)): four importable workflows. A weekday prospecting run that emails a summary or an ALERT, a Dialfire webhook that maps call results onto the outcome contract and throws if the contract breaks, a daily funnel digest that alerts when nothing was created, and an error workflow for the other three. Same ops pattern as the inbound demo: loud failures through the error workflow, silent failures through the digest, a guard at the intake.

**Langdock** ([`langdock/`](langdock/README.md)): three workflow build specs with the Agent instructions. A weekly run where an Agent writes the update for the sales lead, a form any SDR can use to get a call brief, and a webhook where an Agent classifies free text call notes into an outcome, with a confidence gate before anything reaches the CRM. In the other direction, the engine writes the brief text through Langdock's OpenAI compatible completion API when `LANGDOCK_API_KEY` is set (`gtm/llm.py`), so model usage stays in one governed workspace.

The rule across both: numbers and CRM writes come from code; the model only writes or classifies text, and its output passes the engine's validation before it touches the CRM.

## Design decisions

**Spend credits last.** Hard filters, tiering, cooldown, suppression, the CRM account check and the name level contact check all run before the first reveal. People previews are free, reveals are not.

**Signals decay.** A new sales leader from last week is worth more than one from four months ago. Each signal loses half its points every 45 days and is ignored after 180. Fit alone cannot reach tier A, so tier A always means fit plus a reason to call now.

**Waterfall with a phone check.** Providers are asked in order. The engine keeps the first valid email and the first valid phone and stops as soon as the contact is callable. Per provider it counts valid, malformed and missing numbers, which turns "provider X has bad data" from a feeling into a number.

**The ledger is the memory.** Every decision is one line in `.state/ledger.jsonl`. It makes reruns idempotent, it lets a run that hit the credit cap resume where it stopped, and the report is computed from it.

**A hard credit cap.** `--max-credits N` is never exceeded. A company is only started when the worst case for all of its targets still fits, so no account is left half prospected.

**The SDR gets the why.** Each call task carries the tier, the score, the top signal and the source of the phone number.

**Config, not code.** The ICP, signal weights, tiers, personas, SDR routing and dialer rules live in `config/`. Change a weight, rerun `gtm list`, compare.

## Going live

Each system is switched on separately in `.env` (see `.env.example`), so you can point a live CRM sandbox at mock providers first.

| System | Adapter | Status |
|---|---|---|
| HubSpot | `gtm/crm/hubspot.py`, CRM v3 search and object APIs | Written against the public API, not run against a live portal in this repo |
| Cognism | `gtm/providers/cognism.py`, search (free preview) then redeem (credit) | Written against the public docs. Search filter fields depend on your entitlement |
| Lusha | `gtm/providers/lusha.py`, Person API v2 | Written against the public docs |
| Clay | `gtm/providers/clay.py`, webhook push and export read | Clay has no public table API, the webhook source is the supported way in |
| Dialfire | `gtm/dialer/dialfire.py`, create contact in a campaign task | Written against the Dialfire support docs |
| Langdock | `gtm/llm.py`, OpenAI compatible completion API | Written against the Langdock API docs |
| n8n | `n8n/*.json` | Graph and Code node logic tested; workflows 01, 02 and 03 imported and run in n8n 2.49.8 against the engine (`tests/e2e_n8n.py`) |

The honest state: the engine, all seven flows, the HTTP server and the mock adapters are tested end to end (`pytest`, 31 tests, also run in CI). The tests also check every n8n workflow graph and execute the JavaScript of each n8n Code node. `tests/e2e_n8n.py` goes one step further: it starts the engine, imports workflows 01 to 03 into a real n8n (2.49.8), runs them and checks what reached the engine: a first prospecting run creates contacts, a second run creates nothing and raises the ALERT, a Dialfire `nicht_erreicht` closes the task and schedules the retry, the digest reports the funnel. That run found a bug the unit tests could not see: in workflow 02 the Config node replaced the webhook item, so the mapping code read an empty body and rejected every call. Fixed by reading the webhook by name, with a regression test. The live adapters follow each vendor's published API but have not been exercised against paid accounts from this repo. Run `--dry-run` and a sandbox first.

To bring your own accounts, pass `--source your_list.csv` with the columns `domain,name,industry,employees,country,city,signals`, where signals look like `hiring_sales:2026-11-01:3 open SDR roles|funding:2026-10-12:Series B`.

## Data protection

This engine handles personal data of business contacts, so the legal basis and the vendor agreements are yours to settle before a live run. What the code does to help: a suppression list that is checked before any reveal and again on the revealed email, only the fields an SDR needs are written to the CRM, and nothing personal is stored in the repo. All people, companies, emails and phone numbers in `fixtures/` are invented and use `.example` domains.

## Layout

```
config/      icp.yaml, routing.yaml, suppression.txt
fixtures/    synthetic accounts, people and CRM seed
gtm/
  icp.py           fit, signal decay, tiers, persona selection
  normalize.py     domain, company name and phone normalization
  ledger.py        append only run log
  routing.py       round robin SDR assignment, business day due dates
  providers/       mock, cognism, lusha, clay, waterfall
  crm/             mock, hubspot
  dialer/          mock, dialfire
  flows/           the seven flows
  service.py       wires config, adapters and state for every caller
  server.py        HTTP entry point for n8n and Langdock
  llm.py           Langdock completion API client
n8n/         four workflow exports and setup notes
langdock/    workflow build specs and Agent instructions
scripts/     build_n8n.py generates the n8n exports
tests/       unit, pipeline, call flow, server and n8n tests; e2e_n8n.py runs the workflows in a real n8n
docs/        ARCHITECTURE.md, the plate and its source
```

Related: [gtm-actions-practice](https://github.com/Swarno1996/gtm-actions-practice) is the inbound counterpart, a lead scoring pipeline on a GitHub Actions cron. [GTM-Atlas](https://github.com/Swarno1996/GTM-Atlas) turns the patterns of this engine (CRM guard, signal decay, waterfall, call outcome contract) into rules and n8n flows that anyone can reuse.

The plate at the top is drawn by `docs/assets/source/locks.py` (hand-inked style, deterministic).

MIT licensed.
