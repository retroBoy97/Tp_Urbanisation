# API Gateway

Single entry point for e-commerçants. Two distinct behaviours, not just "talks to Camunda":
- **Starting an order**: forwards to Camunda, which starts Process 1 (`traitement-livraison-commande`) — see `camunda/README.md` → *Starting an order*.
- **Tracking an order's status**: calls `getOrder` directly on **ESB Commandes & Finance**, bypassing Camunda — a pure status read doesn't need orchestration (see `camunda/README.md`, end of the *Starting an order* section: "Order tracking does not go through Camunda").

No raw application or service is ever called directly — only Camunda and the ESBs.

Interface: `API e-commerçants (commandes, suivi)` — see `README.md` → *3.3 Outils* and `Docs/Report.pdf` → Figure 6/7.

Status: built and tested with **Kong Gateway** (DB-less/declarative mode, Docker) — `docker-compose.yml` + `kong.yml`. **Listens on port `8000`.**

## Requirements

- **Docker** with the Compose plugin (same as `services/` and `camunda/`) — no Anypoint Platform account needed.
- Reachable: **Camunda** (`8080`) and **ESB Commandes & Finance** (`8082`) — both via `host.docker.internal`, same convention `camunda/docker-compose.yml` already uses.

## Run

```bash
cd api-gateway
docker compose up -d          # start
docker compose restart kong   # reload after editing kong.yml
docker compose up -d          # after editing docker-compose.yml itself (env vars etc.) — recreates the container
```

Both routes verified: tracking matches the ESB's direct response exactly; order submission was confirmed end-to-end (Camunda actually ran `validateOrder` → `checkStock` → `reserveItems` → `scheduleShipment` against the real services), and malformed JSON is rejected with a clean `422 DONNEES_INVALIDES` before reaching Camunda. The `asyncBefore` gap below is confirmed empirically, not just theoretical: the immediate response to order submission never contains `commandeId`, only visible a few seconds later via the process instance's variables.

**Design choice**: a real, distinct API Gateway product (Kong), not a third Mule application, so the Gateway tier is genuinely separate from the ESB tier (different technology, different purpose — single external entry point vs. internal mediation) rather than the same tool doing the same job twice. Chose Kong over MuleSoft Flex Gateway because Flex Gateway requires registering with an Anypoint Platform account even in "local mode" — the same kind of friction hit and avoided earlier with the Camunda SaaS trial. Kong's DB-less mode needs no account, just a declarative `kong.yml`.

**How the two routes work:**
- **Tracking** (`GET /commandes/{commandeId}`): pure proxy to ESB Commandes & Finance's `getOrder` (port `8082`), no transformation.
- **Order submission** (`POST /commandes`): Kong is a pure router and can't reshape JSON bodies on its own, so a `pre-function` Lua script (bundled free with Kong Gateway, no Enterprise license) rewrites the client's plain `{clientId, adresse, articles}` into Camunda's expected `{"variables":{"commande":{"type":"Json","value":"<escaped JSON>"}}}` before proxying to Camunda's start-process endpoint.

**Known gap, not yet resolved**: Camunda's service tasks run `asyncBefore` (see `camunda/README.md`), so the start-process call returns before `validateOrder` has actually run — the response won't contain the generated `commandeId` yet. `withVariablesInReturn: true` is set in case it's already resolved by response time, but there's no guarantee. How the e-commerçant actually learns their `commandeId` for later tracking calls is an open product question, not just a build detail — worth raising with the team rather than assuming it away.

Responsible: Maher
