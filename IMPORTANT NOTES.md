# IMPORTANT NOTES – Dependencies on the services step

This document explains, for each team member, what they need from the **services and data contracts step** (Step 1), where to find it, and which files matter for their task. It follows the task division in `Docs/Assigned_Tasks.pdf` and the order in `Docs/Timeline_Dependencies.pdf`.

**Task swap:** Kraiem implemented the services, the databases and the common JSON message model (originally Iyed's task). Iyed takes over linking the services through the processes (originally Kraiem's task).

**Place in the timeline:** this step covers the T2 deliverables that the other components depend on (API/JSON contracts, database schemas, event) and the services part of T3. The T3 work of Chedli, Maher and Saidi can now start in parallel, followed by T4 (deployment and integration).

**Placeholders.** To test the services before the other components exist, some temporary elements were added. They are **not** the final deliverables, and their owners must build the real versions themselves:

| Placeholder | Owner |
|---|---|
| In-memory mock of the Finance adapter (`services/mock-finance-adapter/`) | 🚨 [Saidi](#-saidi) |
| RabbitMQ container and default broker configuration | 🚨 [Maher](#-maher) |
| `demo_flow.py` chaining the services by hand, in place of Camunda | 🚨 [Chedli](#-chedli), 🚨 [Iyed](#-iyed) |
| `demo_flow.py` running the demo scenario with direct calls, without the Gateway or Camunda | 🚨 [Dhia](#-dhia) |
| Single-machine `docker-compose.yml` | 🚨 [Yassine](#-yassine) |
| Repository README and structure | 🚨 [Refka](#-refka) |

**Read first:** [`README.md`](README.md) (overview), [`services/README.md`](services/README.md) (how to run, call order, configuration) and [`contracts/README.md`](contracts/README.md) (message formats, identifiers, errors).

---

## 🚨 Maher
**Task:** real middleware: two Mule ESBs, a real API Gateway, and the broker for the *Livraison confirmée* event.

**Needs from the services step**

| Need | Where |
|---|---|
| Exact API of each service, to import into Mule | `contracts/order-service.yaml`, `stock-service.yaml`, `shipment-service.yaml`, `invoice-service.yaml`, `payment-service.yaml` |
| Service ports and addresses | `services/README.md` → *Endpoints* |
| Event format, exchange, routing key and queue | `contracts/livraison-confirmee.json`, `services/README.md` → *Event and broker* |
| Common error format to pass through unchanged | `contracts/README.md` → *Errors* |

**Which services sit behind which ESB**
- **ESB Exécution** → StockService (8002), ShipmentService (8003)
- **ESB Commandes & Finance** → OrderService (8001), InvoiceService (8004), PaymentService (8005)
- `getOrder` (`GET /commandes/{id}`) is the tracking operation reached directly from the API Gateway.

**Placeholder: the broker**
- *What was done:* `docker-compose.yml` runs a RabbitMQ container. ShipmentService publishes `LivraisonConfirmee` to the exchange `logisphere.events` (routing key `livraison.confirmee`) and declares a durable queue `livraison.confirmee`. All the publishing code is in one function, `publish()` in `services/shipment-service/shipment_service.py`.
- *Why:* to prove the event is really published before the event bus exists.
- *To build yourself:* choose and configure the broker for the event bus (RabbitMQ is only the default). If you keep RabbitMQ, give its address for `RABBITMQ_URL`. If you choose another broker, tell Kraiem so that `publish()` can be adapted.

---

## 🚨 Chedli
**Task:** model the two processes in Camunda (BPMN), with the *Livraison confirmée* message event.

**Needs from the services step**

| Need | Where |
|---|---|
| Order of the service calls for each process, and the status to set after each step | `services/README.md` → *Process call order* |
| Operation names to use for the service tasks (`validateOrder`, `reserveItems`…) | `contracts/README.md` → *Services and operations* |
| Status cycle (`RECUE → … → PAYEE`) | `contracts/README.md` → *Order status cycle* |
| Event payload and correlation key (`commandeId`) | `contracts/livraison-confirmee.json` |
| Error codes to model as BPMN errors (e.g. `409 STOCK_INSUFFISANT`) | `contracts/README.md` → *Errors* |

**Points for the BPMN**
- Process 1 ends by **waiting** for the `LivraisonConfirmee` message, correlated by `commandeId`. It is not a service call.
- "Préparer le colis" is a manual (user) task, after which the status becomes `PREPAREE`.
- Process 2 takes the order's `montantTotal` (returned by `validateOrder` or `getOrder`) for `generateInvoice`, and the returned `factureId` for `recordPayment`.
- `reserveItems`, `scheduleShipment` and `confirmDelivery` can be retried safely, so Camunda retries are allowed on those tasks.

**Placeholder: the orchestration**
- *What was done:* `services/demo_flow.py` calls the services in the order of the two processes and sets the statuses itself.
- *Why:* to validate the services end to end before Camunda exists.
- *To build yourself:* the two BPMN processes executed by Camunda. `demo_flow.py` is a reference for the order of the steps only; it is not part of the final system.

---

## 🚨 Iyed
**Task:** implement both processes by linking Camunda to the services (task swapped with Kraiem).

**Needs from the services step**

| Need | Where |
|---|---|
| Request and response bodies, status codes and errors of every operation | `contracts/*.yaml` (or Swagger at `http://localhost:800X/docs`) |
| Call order and statuses | `services/README.md` → *Process call order* |
| How to read the event from the broker | `services/README.md` → *Event and broker* |
| Running everything locally to test the wiring | `services/README.md` → *Run* (`docker compose up -d --build`) |

**Points for the linking**
- Something must read the `livraison.confirmee` queue and correlate each message with the waiting Camunda process (by `commandeId`). Agree with Chedli and Maher on who implements this bridge.
- Every error has the same JSON shape `{"erreur", "message"}`, so one error handler covers all services.

**Placeholder:** see 🚨 [Chedli](#-chedli). `demo_flow.py` replaces the linking until Camunda is wired.

---

## 🚨 Saidi
**Task:** the simulated legacy accounting application (with its own database) and the Finance adapter (file or SOAP).

**Needs from the services step**

| Need | Where |
|---|---|
| The interface your adapter must expose | `contracts/finance-adapter.yaml` |
| Messages it receives and returns (`DemandeFacture` → `FactureGeneree`, `DemandePaiement` → `PaiementEnregistre`) | `contracts/README.md` → *Messages* and *Finance adapter* |
| How InvoiceService and PaymentService call it, and how they handle errors | `services/common/adapter.py` |

**Contract to respect**
- `POST /factures {commandeId, montant}` → `201 FactureGeneree`, where `factureId` (`FAC-1`, `FAC-2`…) is generated by the accounting application. A second request for the same order returns the existing invoice.
- `POST /paiements {commandeId, factureId, referencePaiement, montant}` → `201 PaiementEnregistre`. Return `404 INTROUVABLE` for an unknown invoice and `422 DONNEES_INVALIDES` if the amount does not settle the invoice.
- Errors use the common format `{"erreur": "...", "message": "..."}`. They are passed back to the caller unchanged.

**Placeholder: the mock Finance adapter**
- *What was done:* `services/mock-finance-adapter/` implements the contract above in memory. There is no accounting application, no BD Finance, and no SOAP or file exchange, and the data is lost on restart.
- *Why:* so InvoiceService and PaymentService could be built and tested before the real adapter exists.
- *To build yourself:* the simulated legacy accounting application with BD Finance, and the real adapter between it and the services. To switch the services to it, set `FINANCE_ADAPTER_URL` to your adapter's address and stop the mock (`services/README.md` → *Configuration*).

---

## 🚨 Yassine
**Task:** deploy the services, ESBs, Camunda, broker and databases on separate machines and show that they communicate during a request.

**Needs from the services step**

| Need | Where |
|---|---|
| Container images of the services | One `Dockerfile` per service folder in `services/` |
| Containers, ports, health checks, volumes | `services/docker-compose.yml` |
| Environment variables pointing to other machines | `services/README.md` → *Configuration* |
| Ports that must be reachable from other machines | 8001–8005 (services), 8090 (Finance adapter), 5672 (broker) |
| A quick end-to-end check across machines | `services/demo_flow.py` with `ORDER_URL`, `STOCK_URL`… set to the remote addresses |

**Points for the deployment**
- Keep each database on the same machine as its services: `pg-ventes` with OrderService, `pg-logistique` with StockService and ShipmentService. The databases do not need to be reachable from outside.
- `docker compose up -d <service>` starts only that service and what it depends on.
- Every service logs the caller's IP, which proves that requests come from another machine.
- On Linux, every machine needs the one-time `docker` group step (`services/README.md` → *Requirements*).

**Placeholder: the single-machine compose file**
- *What was done:* `services/docker-compose.yml` runs everything on one machine.
- *Why:* to build and test the services as a whole.
- *To build yourself:* the multi-machine deployment (for example one compose file per machine in `/deployment`) with the addresses of the other machines.

---

## 🚨 Dhia
**Task:** prepare the demo scenario.

**Needs from the services step**

| Need | Where |
|---|---|
| Initial data available for the demo (merchant `SHOP-12`, products, `SKU-ECRAN-27` out of stock) | `services/README.md` → *Run*, and the `db.sql` files |
| Resetting the data before the demo | `docker compose down -v && docker compose up -d` |
| Values to check at each step (statuses, IDs, amounts) | `services/README.md` → *Process call order* |

**Placeholder: the demo scenario**
- *What was done:* `services/demo_flow.py` already runs the five steps of the scenario (order, fulfilment, delivery confirmation triggering invoicing, payment, final status `PAYEE`), but it calls the services **directly**.
- *Why:* to validate that the services support the scenario end to end.
- *To build yourself:* the demo scenario through the final architecture. The order is sent **through the API Gateway**, Camunda chains the steps, and the delivery confirmation triggers invoicing through the event. `demo_flow.py` can be used as a reference for the steps and the expected values.

---

## Salma
**Task:** collect the evidence for the report: Camunda Cockpit screenshots, ESB logs, request/response examples.

**Where to find evidence on the services side**

| Evidence | Where |
|---|---|
| Request/response examples | Swagger page of each service (`http://localhost:800X/docs` → *Try it out*) |
| Logs showing the caller's IP | `docker compose logs <service>` |
| The published event waiting in the broker | RabbitMQ dashboard `http://localhost:15672` → *Queues* → `livraison.confirmee` |
| Data written in the databases | `psql` commands in `services/README.md` → *Databases* |
| Full scenario output | `python services/demo_flow.py --errors` |

---

## Ala
**Task:** Phase D deployment diagram (technology layer).

**Needs from the services step:** the technical facts of the services for the deployment diagram.

| Information | Where |
|---|---|
| Components and their ports | `services/README.md` → *Endpoints* |
| Protocols | HTTP/JSON between the ESBs and the services, AMQP (5672) for the broker, PostgreSQL (5432) between the services and their databases |
| Databases, tables and owners | `services/README.md` → *Databases* |
| Containers | `services/docker-compose.yml` |

---

## Louay
**Task:** the technical choices section.

**Choices made in the services step, to justify in the report**

| Choice | Reason |
|---|---|
| REST/JSON with OpenAPI | Standard, language-neutral, importable into Mule |
| Python with FastAPI | Short code, automatic validation and API documentation |
| PostgreSQL, one database per department, one database user per service | One master application per data item; each service can only write its own tables |
| RabbitMQ (default broker) | Simple to run, supported by Mule; to be confirmed with Maher |
| Docker containers | Identical execution on every machine, which is needed for the multi-machine deployment |
| Mock Finance adapter | The services can be tested independently of the legacy accounting application |

Details: `README.md` → *Step 1*, `contracts/README.md`.

---

## 🚨 Refka
**Task:** the GitHub repository with its structure and README.

**Placeholder: repository README and structure**
- *What was done:* a root `README.md` (overview, structure, Step 1) and the `contracts/` and `services/` folders.
- *Why:* to document the services step for the team and the professor.
- *To build yourself:* complete the repository structure from the task division (`/docs`, `/archimate`, `/camunda`, `/esb-orders-finance`, `/esb-execution`, `/deployment`; the current `Docs/` folder is to be renamed `docs/`) and extend the README with the run instructions of the other components.

---

## Yasmine
**Task:** the section *Résultats d'implémentation et d'exécution des workflows*.

**Needs from the services step:** material for the results section.
- The output of `python services/demo_flow.py --errors`, showing every step and the error handling
- Request/response examples and screenshots collected by Salma
- The list of implemented services and operations: `README.md` → *Step 1*

---

## Fedi
**Task:** Phases G and H (risks, success indicators, change management, governance).

**Elements from the services step useful for the risk analysis**
- Failure handling: if the broker or the Finance adapter is down, the services return a clear `502` error and the operation can be retried without duplicates.
- Library versions are pinned in every `requirements.txt` to the tested versions, so a rebuild cannot change behaviour.
- Database passwords are for demonstration only, which is a security point to mention for a real deployment.

---

## Kraiem
**Task:** the services step (this work).

Contact Kraiem for any change to the contracts. A contract change is made in the code, the files in `contracts/` are regenerated with `python services/export_contracts.py`, and both are committed together.
