# ESB Exécution

Mediates between Camunda and the Logistics domain. Exposes the contracts of:
- **StockService** (`checkStock`, `reserveItems`) — see `contracts/stock-service.yaml`
- **ShipmentService** (`scheduleShipment`, `trackDelivery`, `confirmDelivery`) — see `contracts/shipment-service.yaml`

Also owns the broker side of the *Livraison confirmée* event: reads the `livraison.confirmee` queue (manual ack) and forwards it to Camunda as a BPMN message event (`POST /engine-rest/message`, message name `LivraisonConfirmee`, correlation key `commandeId` as `businessKey`, `all: true`) — confirmed against `camunda/README.md`.

Never calls ESB Commandes & Finance directly — only Camunda talks to both ESBs.

Status: built and tested. 5/5 HTTP operations (`checkStock`, `reserveItems`, `scheduleShipment`, `trackDelivery`, `confirmDelivery`) plus the broker listener, all verified, including a full live run: order → Process 1 → manual warehouse task → delivery confirmed → event published → consumed here → Process 2 auto-started in Camunda, zero incidents. Mule / Anypoint Studio project (Mule Server 4.12.2 EE), built by hand rather than imported from a spec, since Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Responsible: Maher
