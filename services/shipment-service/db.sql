-- BD Logistique: delivery data, owned by ShipmentService

CREATE ROLE shipment_user LOGIN PASSWORD 'shipment_pwd';

CREATE TABLE tournees (
    numero         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    livraison_id   TEXT GENERATED ALWAYS AS ('LIV-' || numero) STORED UNIQUE,
    commande_id    TEXT NOT NULL UNIQUE,
    adresse        TEXT NOT NULL,
    statut         TEXT NOT NULL DEFAULT 'PLANIFIEE' CHECK (statut IN ('PLANIFIEE','LIVREE')),
    date_prevue    TIMESTAMPTZ NOT NULL,
    date_livraison TIMESTAMPTZ
);

GRANT SELECT, INSERT, UPDATE ON tournees TO shipment_user;
