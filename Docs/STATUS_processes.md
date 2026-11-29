# Status of the two processes and the integration (2026-11-29)

Owner of this file: Iyed (task "Implement both processes" + ArchiMate file). Read it before working on Camunda, the ESBs, the Gateway or the demo.

## 1. What works today

The **full target chain** runs end to end on one machine, with real middleware only:

```
Merchant ──HTTP──▶ API Gateway (Kong, :8000)
                     ├─ POST /commandes ─────────▶ Camunda (:8080) starts Process 1
                     └─ GET /commandes/{id} ─────▶ ESB Commandes & Finance (:8082) ─▶ OrderService
Camunda ──HTTP──▶ ESB Commandes & Finance (Mule, :8082) ─▶ OrderService :8001, InvoiceService :8004, PaymentService :8005
        ──HTTP──▶ ESB Exécution (Mule, :8081)           ─▶ StockService :8002, ShipmentService :8003
ShipmentService ──AMQP──▶ RabbitMQ (:5672, queue livraison.confirmee) ──▶ ESB Exécution listener ──▶ Camunda /engine-rest/message
```

Command: `python camunda/run_scenario.py --via-gateway --no-forward --errors` → `Scenario completed.`, exit 0, 0 incidents. One order goes RECUE → … → PAYEE; Process 1 ends `LIVREE`, Process 2 ends `PAYEE`; the two refusal paths (unknown merchant, out of stock) end correctly. Queue stats for the run: 1 published, 1 delivered, 1 acked, 0 left.

**Still TEMPORARY** (sent by the script, labelled `[TEMPORARY]`): the Finance events `FactureValidee` and `PaiementEnregistre`. They wait for the accounting stand-in + Finance adapter (Saidi) and their relay through ESB Commandes & Finance (Maher), after the payment decision (section 4, item 4).

## 2. How to run the full chain

| # | Component | Command / action | Port |
|---|---|---|---|
| 1 | Services, databases, RabbitMQ | `cd services && docker compose up -d --build` | 8001–8005, 8090, 5672/15672 |
| 2 | Camunda (ESB mode is the default) | `cd camunda && docker compose up -d --build` | 8080 |
| 3 | Both ESBs | Anypoint Studio: import `esb-execution` and `esb-orders-finance` (copy into workspace), run both in one run configuration | 8081, 8082 |
| 4 | API Gateway | `cd api-gateway && docker compose up -d` | 8000 |
| 5 | Scenario | `python camunda/run_scenario.py --via-gateway --no-forward --errors` | |

Rules (each one cost us a failed run):
- **Reset services and Camunda together** (`docker compose down -v && docker compose up -d` in both). Order numbers restart at `CMD-1` and collide with old Camunda instances.
- **Purge the queue `livraison.confirmee`** (RabbitMQ dashboard → Queues → Purge) before the ESB listener starts, or old events start duplicate Process 2 instances.
- **Start the ESB listener after the broker is up.** It has no reconnection strategy.
- **Always `--no-forward` while the listener runs**, or the event is sent twice and starts a second Process 2.
- **Mule runtime:** a fresh Anypoint Studio (7.19) ships Mule 4.8.12 and can no longer download 4.12. Until the repo is set to 4.8, edit the workspace copy: `mule-artifact.json` → `"minMuleVersion": "4.8.0"`, `pom.xml` → `<app.runtime>4.8.12</app.runtime>`.
- **Windows:** if a local "RabbitMQ" Windows service is installed, stop it (admin PowerShell: `Stop-Service RabbitMQ; Set-Service RabbitMQ -StartupType Manual`); it hides the Docker broker on localhost:5672.
- **Without the ESBs** (testing only): `cd camunda && docker compose -f docker-compose.yml -f docker-compose.direct.yml up -d` points Camunda straight at the services.

Full scenario documentation: [`camunda/SCENARIO.md`](../camunda/SCENARIO.md).

## 3. Test results

| Test | Result |
|---|---|
| Services alone (`services/demo_flow.py --errors`) | OK |
| Both processes through Camunda, direct mode | OK (P1 5.1 s, P2 6.4 s) |
| Both processes through both ESBs | OK, 0 incidents |
| Full chain through the Gateway, event through RabbitMQ + ESB listener | OK, 0 incidents |
| A service down (InvoiceService, then the Finance adapter) | Incident in Cockpit after 3 attempts (~30 s); retry (tested with `PUT /engine-rest/job/{id}/retries`, same as Cockpit's Retry) resumes; order reaches PAYEE |
| Each ESB alone (valid call, 404, 422 passed through) | OK. Service down → Mule's own 500 (not the common error format) |
| Listener with OrderService down for 80 s | Nothing lost, nothing duplicated, but ~3,000 redeliveries with no delay and ~1.5 M Camunda log lines |
| Delivery confirmed before the parcel is prepared (event race) | **Fails**: the event only starts P2, which invoices an order that is not delivered yet; P1 then waits forever and the FACTUREE update fails with 409; resending the event starts a second P2 |

Evidence (logs, queue stats, Camunda history, TCP traces) is kept outside the repo by Iyed (`evidence/step1.9`, `evidence/step1.9b`); ask him for it for the report.

## 4. Open issues (owner → what to decide or do)

| # | Issue | Owner | Proposal |
|---|---|---|---|
| 1 | **Event race** (section 3, last row) | Salma, Chedli | `LivraisonConfirmee` goes to Process 1 only (no `all`); after "Passer à Livrée", Process 1 starts Process 2 with a new message. Also removes duplicate P2s from redelivered events. |
| 2 | **Merchant gets no `commandeId` from the Gateway** (Camunda answers before validation; 200 even for a refused merchant) | Salma, Chedli + Maher | No `asyncBefore` on "Valider la commande" only, so the start call returns `commandeId` or the refusal; Kong returns only `commandeId` + status, errors as `{"erreur","message"}`. |
| 3 | **Listener retries in a tight loop** | Maher + Salma, Chedli | Maher: delay between retries + dead-letter queue. BPMN: `asyncBefore` on the 3 status updates after message events (Livrée, Facturée, Payée) so a down service becomes a Cockpit incident instead of a refused message. |
| 4 | **Payment design**: P2 waits for `FactureValidee` + `PaiementEnregistre` and never calls PaymentService | Kraiem, Saidi, Salma | Drop `FactureValidee` (FACTUREE right after the invoice), keep `PaiementEnregistre` from the accounting side. Then Saidi builds the adapter events and Maher the relay. |
| 5 | **Mule version** 4.12.2 in the repo, 4.8.12 available | Maher | Set 4.8.0 / 4.8.12 in both ESBs. |
| 6 | **Multi-machine blockers**: hard-coded addresses: `localhost` in both ESBs and the listener (Camunda, RabbitMQ), `host.docker.internal` in `kong.yml`; RabbitMQ `guest` only works locally; Kong compose lacks `extra_hosts: host.docker.internal:host-gateway` | Maher, then Yassine | Properties for every address, a dedicated RabbitMQ user, `extra_hosts` in the Gateway compose. |
| 7 | **No ESB logs** for the evidence | Maher | One Logger per flow. |
| 8 | Kong route `/commandes` matches by prefix: a `POST /commandes/...` is forwarded to Camunda, which answers its own `404 NotFoundException` (no process is started, but Camunda's error format reaches the merchant) | Maher | Exact path match. |
| 9 | `services/demo_flow.py` prints ✓ for the broker even when the check fails | Kraiem | Fix the check. |
| 10 | `camunda/README.md`: "retries 3 times" is "3 attempts in total"; reset row should say to reset Camunda with the services; link to `SCENARIO.md` | Salma | Wording only. |

## 5. Next steps

1. Decisions 1 to 4 above (owners named). Once agreed, the BPMN changes are applied on a branch and the full chain is re-run.
2. Saidi: accounting stand-in + Finance adapter events; Maher: relay. Then the scenario runs with `--no-finance-events` and nothing is TEMPORARY.
3. Maher: items 5 to 8. Then Yassine: multi-machine deployment (step 1.10), re-run of the scenario across machines, evidence for Salma.
4. Report: Fig. 6 and its text are ready (Iyed); results section uses section 3 of this file.

## 6. ArchiMate model

The current model is in [`archimate/`](../archimate/README.md) (Open Exchange XML, v3.2): teacher's notes 1 to 5 applied to the TO-BE view, sub-goals as Outcomes, data objects linked to their master application. **Start every new view from this file and reuse its elements** so names match across diagrams; send your `.archimate` file to Iyed, who merges all views into the final export.
