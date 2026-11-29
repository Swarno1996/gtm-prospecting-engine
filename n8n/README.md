# n8n layer

Four workflows that orchestrate the engine. n8n owns triggers, routing and alerting; the Python engine owns the logic. Each HTTP Request node calls the engine's server (`python -m gtm serve`).

| File | Trigger | Flow |
|---|---|---|
| `01_scheduled_prospecting.json` | Weekdays 07:00 | Config, `POST /prospect`, build summary, IF alert, Gmail ALERT or run summary |
| `02_dialfire_call_outcome.json` | Webhook from a Dialfire webhook task | Config, map Dialfire fields (throws on a broken contract), `POST /call-outcome`, respond |
| `03_daily_funnel_digest.json` | Daily 09:00 | Config, `GET /report`, format, Gmail digest (ALERT when nothing was created) |
| `04_error_alerts.json` | Error Trigger | Gmail with workflow name, failing node, error message and execution link |

Each graph below is drawn from the workflow's own connections (rounded: trigger, double box: Code node, diamond: decision).

### GTM 01: Scheduled prospecting run

```mermaid
flowchart LR
    n0(["Weekdays 07:00"]):::trig
    n1["Config"]:::act
    n2["Run prospecting"]:::act
    n3[["Build summary"]]:::code
    n4{"Needs attention?"}:::dec
    n5["Send ALERT"]:::act
    n6["Send run summary"]:::act
    n0 --> n1
    n1 --> n2
    n2 --> n3
    n3 --> n4
    n4 -->|yes| n5
    n4 -->|no| n6
    classDef trig fill:#efe5cf,stroke:#2a2018,color:#2a2018
    classDef dec fill:#fff8e8,stroke:#9a2a1c,color:#2a2018
    classDef code fill:#e6efe9,stroke:#2f5d50,color:#1d332c
    classDef store fill:#e9e4f2,stroke:#4b3d78,color:#2a2240
    classDef sub fill:#e3edf5,stroke:#2b4f6e,color:#1c3247
    classDef ai fill:#f6e7e1,stroke:#9a2a1c,color:#3d1a12
    classDef act fill:#ffffff,stroke:#6b5f50,color:#2a2018
```

### GTM 02: Dialfire call outcome to CRM

```mermaid
flowchart LR
    n0(["Dialfire webhook"]):::trig
    n1["Config"]:::act
    n2[["Map Dialfire fields"]]:::code
    n3["Write outcome to CRM"]:::act
    n4["Respond"]:::act
    n0 --> n1
    n1 --> n2
    n2 --> n3
    n3 --> n4
    classDef trig fill:#efe5cf,stroke:#2a2018,color:#2a2018
    classDef dec fill:#fff8e8,stroke:#9a2a1c,color:#2a2018
    classDef code fill:#e6efe9,stroke:#2f5d50,color:#1d332c
    classDef store fill:#e9e4f2,stroke:#4b3d78,color:#2a2240
    classDef sub fill:#e3edf5,stroke:#2b4f6e,color:#1c3247
    classDef ai fill:#f6e7e1,stroke:#9a2a1c,color:#3d1a12
    classDef act fill:#ffffff,stroke:#6b5f50,color:#2a2018
```

### GTM 03: Daily funnel digest

```mermaid
flowchart LR
    n0(["Daily 09:00"]):::trig
    n1["Config"]:::act
    n2["Get funnel report"]:::act
    n3[["Format digest"]]:::code
    n4["Send digest"]:::act
    n0 --> n1
    n1 --> n2
    n2 --> n3
    n3 --> n4
    classDef trig fill:#efe5cf,stroke:#2a2018,color:#2a2018
    classDef dec fill:#fff8e8,stroke:#9a2a1c,color:#2a2018
    classDef code fill:#e6efe9,stroke:#2f5d50,color:#1d332c
    classDef store fill:#e9e4f2,stroke:#4b3d78,color:#2a2240
    classDef sub fill:#e3edf5,stroke:#2b4f6e,color:#1c3247
    classDef ai fill:#f6e7e1,stroke:#9a2a1c,color:#3d1a12
    classDef act fill:#ffffff,stroke:#6b5f50,color:#2a2018
```

### GTM 04: Error alerts

```mermaid
flowchart LR
    n0(["On workflow error"]):::trig
    n1["Send error alert"]:::act
    n0 --> n1
    classDef trig fill:#efe5cf,stroke:#2a2018,color:#2a2018
    classDef dec fill:#fff8e8,stroke:#9a2a1c,color:#2a2018
    classDef code fill:#e6efe9,stroke:#2f5d50,color:#1d332c
    classDef store fill:#e9e4f2,stroke:#4b3d78,color:#2a2240
    classDef sub fill:#e3edf5,stroke:#2b4f6e,color:#1c3247
    classDef ai fill:#f6e7e1,stroke:#9a2a1c,color:#3d1a12
    classDef act fill:#ffffff,stroke:#6b5f50,color:#2a2018
```


These follow the ops pattern from the inbound demo in [gtm-actions-practice](https://github.com/Swarno1996/gtm-actions-practice): loud failures through an error workflow, silent failures caught by a daily digest that alerts on zero, and a contract guard at the intake so a renamed field crashes instead of passing empty data downstream.

## Import

1. In n8n: Workflows, Import from File, pick a JSON file.
2. Create one credential of type Header Auth: name `X-GTM-Secret`, value your `GTM_SERVER_SECRET`. Select it in every HTTP Request node.
3. Connect a Gmail credential on the Gmail nodes.
4. Set `engineUrl` and `alertEmail` in each Config node, and the recipient in workflow 04.
5. Import 04 first, then set it as the Error Workflow in the settings of 01, 02 and 03.
6. For 02: create a webhook task in your Dialfire campaign pointing at the production webhook URL. Run one test call, pin the execution, and check the field names and status values against `STATUS_MAP` in the Map Dialfire fields node.

## Tested in a real n8n

`tests/e2e_n8n.py` imports 01, 02 and 03 into a throwaway n8n, points them at `python -m gtm serve` in mock mode and runs them. Only what cannot run offline is swapped: the schedule and webhook triggers start manually, Gmail and Respond become No Op.

```bash
npm install n8n            # n8n 2.x needs Node 24
N8N_BIN=./node_modules/.bin/n8n python tests/e2e_n8n.py
```

## Editing

The JSON files are generated by `scripts/build_n8n.py`. Change the script and rerun it rather than editing the JSON by hand, so ids and connections stay consistent. `tests/test_n8n.py` checks that every connection points at a real node and every node is reachable from a trigger.
