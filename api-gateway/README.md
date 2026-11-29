# API Gateway

Single entry point for e-commerçants. Two distinct behaviours, not just "talks to Camunda":
- **Starting an order**: forwards to Camunda, which starts Process 1 (`traitement-livraison-commande`) — see `camunda/README.md` → *Starting an order*.
- **Tracking an order's status**: calls `getOrder` directly on **ESB Commandes & Finance**, bypassing Camunda — a pure status read doesn't need orchestration (see `camunda/README.md`, end of the *Starting an order* section: "Order tracking does not go through Camunda").

No raw application or service is ever called directly — only Camunda and the ESBs.

Interface: `API e-commerçants (commandes, suivi)` — see `README.md` → *3.3 Outils* and `Docs/Report.pdf` → Figure 6/7.

Status: not yet built. Will be a Mule / Anypoint Studio project (Mule Server 4.12.2 EE), built by hand rather than imported from a spec, since the current Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Responsible: Maher
