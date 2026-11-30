# ESB Exécution

Mediates between Camunda and the Logistics domain. Exposes the contracts of:
- **StockService** (`checkStock`, `reserveItems`) — see `contracts/stock-service.yaml`
- **ShipmentService** (`scheduleShipment`, `trackDelivery`, `confirmDelivery`) — see `contracts/shipment-service.yaml`

Also owns the broker side of the *Livraison confirmée* event: reads the `livraison.confirmee` queue (manual ack) and forwards it to Camunda as a BPMN message event (`POST /engine-rest/message`, message name `LivraisonConfirmee`, correlation key `commandeId` as `businessKey`, `all: true`) — confirmed against `camunda/README.md`.

The root Compose broker creates and binds the delivery queue on startup, so the listener can start before the first shipment is confirmed.

Never calls ESB Commandes & Finance directly — only Camunda talks to both ESBs.

Status: built and tested. 5/5 HTTP operations (`checkStock`, `reserveItems`, `scheduleShipment`, `trackDelivery`, `confirmDelivery`) plus the broker listener, all verified, including a full live run: order → Process 1 → manual warehouse task → delivery confirmed → event published → consumed here → Process 2 auto-started in Camunda, zero incidents. Mule / Anypoint Studio project (Mule Server 4.12.2 EE), built by hand rather than imported from a spec, since Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

**Listens on port `8081`.**

## Requirements

- **Anypoint Studio** with the **Mule Server 4.12.2 EE** runtime (the default bundled with recent Studio versions).
- **JDK 17** (Temurin recommended) — Mule 4.12 runs on Java 17 only, not the 8–12 range older course material assumes.
- The **AMQP Connector** module (already declared in `pom.xml`; Studio resolves it automatically on import — no manual "Search in Exchange" step needed for a fresh checkout).
- `StockService` (`8002`), `ShipmentService` (`8003`), and **RabbitMQ** (`5672`) running via the [root stack](../README.md#54-running-everything-in-order).

## Run

1. Open the project in Anypoint Studio.
2. **Run → Run Configurations...** → create (or reuse) a Mule Application configuration with **both** `esb-execution` and `esb-orders-finance` checked under "Mule projects to launch", then **Run**.
   Launching either project on its own with a separate "Run As → Mule Application" can silently stop the other one — they share one embedded runtime unless launched together this way.

Responsible: Maher
