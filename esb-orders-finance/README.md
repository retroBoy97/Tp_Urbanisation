# ESB Commandes & Finance

Mediates between Camunda (and the API Gateway, for order tracking) and the Ventes/Finance domain. Exposes the contracts of:
- **OrderService** (`validateOrder`, `updateOrderStatus`, `getOrder`) — see `contracts/order-service.yaml`
- **InvoiceService** (`generateInvoice`) — see `contracts/invoice-service.yaml`
- **PaymentService** (`recordPayment`) — see `contracts/payment-service.yaml`

`getOrder` is called both by Camunda's Process 2 (step 2, to read the amount to invoice — see `camunda/README.md`) and directly by the API Gateway for order tracking, bypassing Camunda.

Never calls ESB Exécution directly — only Camunda talks to both ESBs.

Status: 5/5 operations built and tested (`validateOrder`, `updateOrderStatus`, `generateInvoice`, `recordPayment`, `getOrder`). Mule / Anypoint Studio project (Mule Server 4.12.2 EE), built by hand rather than imported from a spec, since Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

The [Finance adapter](../services/finance-adapter/README.md) sends `FactureValidee` and `PaiementEnregistre` to `POST /finance/events`. Mule forwards them to Camunda's `POST /engine-rest/message`, preserving its response status so the adapter can retry a failed correlation. Override `camunda.host` and `camunda.port` when Mule and Camunda run on different hosts.

**Listens on port `8082`.**

## Requirements

- **Anypoint Studio** with the **Mule Server 4.12.2 EE** runtime (the default bundled with recent Studio versions).
- **JDK 17** (Temurin recommended) — Mule 4.12 runs on Java 17 only, not the 8–12 range older course material assumes.
- `OrderService` (`8001`), `InvoiceService` (`8004`), and `PaymentService` (`8005`) running via the [root stack](../README.md#54-running-everything-in-order).

## Run

1. Open the project in Anypoint Studio.
2. **Run → Run Configurations...** → create (or reuse) a Mule Application configuration with **both** `esb-orders-finance` and `esb-execution` checked under "Mule projects to launch", then **Run**.
   Launching either project on its own with a separate "Run As → Mule Application" can silently stop the other one — they share one embedded runtime unless launched together this way.

Responsible: Maher
