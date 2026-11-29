# ESB Commandes & Finance

Mediates between Camunda (and the API Gateway, for order tracking) and the Ventes/Finance domain. Exposes the contracts of:
- **OrderService** (`validateOrder`, `updateOrderStatus`, `getOrder`) — see `contracts/order-service.yaml`
- **InvoiceService** (`generateInvoice`) — see `contracts/invoice-service.yaml`
- **PaymentService** (`recordPayment`) — see `contracts/payment-service.yaml`

`getOrder` is called both by Camunda's Process 2 (step 2, to read the amount to invoice — see `camunda/README.md`) and directly by the API Gateway for order tracking, bypassing Camunda.

Never calls ESB Exécution directly — only Camunda talks to both ESBs.

Status: 5/5 operations built and tested (`validateOrder`, `updateOrderStatus`, `generateInvoice`, `recordPayment`, `getOrder`). Mule / Anypoint Studio project (Mule Server 4.12.2 EE), built by hand rather than imported from a spec, since Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Pending: the Finance-message relay (`FactureValidee`/`PaiementEnregistre` → Camunda), blocked on Saidi's real Finance adapter — see `camunda/README.md` → *Finance events*.

Responsible: Maher
