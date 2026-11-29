# API Gateway

Single entry point for e-commerçants: receives orders and tracking requests, and talks only to Camunda. No application or ESB is exposed directly.

Interface: `API e-commerçants (commandes, suivi)` — see `README.md` → *3.3 Outils* and `Docs/Report.pdf` → Figure 6/7.

Status: not yet built. Will be a Mule / Anypoint Studio project (Mule Server 4.4.0), built by hand rather than imported from a spec, since the current Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Responsible: Maher
