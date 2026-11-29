-- BD Ventes: CRM data, owned by OrderService

CREATE TABLE clients (
    client_id TEXT PRIMARY KEY CHECK (client_id ~ '^SHOP-[0-9]+$'),
    nom       TEXT NOT NULL
);

CREATE TABLE commandes (
    numero      INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    commande_id TEXT GENERATED ALWAYS AS ('CMD-' || numero) STORED UNIQUE,
    client_id   TEXT NOT NULL REFERENCES clients,
    adresse     TEXT NOT NULL,
    statut      TEXT NOT NULL DEFAULT 'RECUE' CHECK (statut IN
                ('RECUE','VALIDEE','RESERVEE','PREPAREE','EXPEDIEE','LIVREE','FACTUREE','PAYEE')),
    maj_le      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lignes_commande (
    numero        INTEGER REFERENCES commandes ON DELETE CASCADE,
    sku           TEXT NOT NULL,
    quantite      INTEGER NOT NULL CHECK (quantite > 0),
    prix_unitaire NUMERIC(10,2) NOT NULL CHECK (prix_unitaire > 0),
    PRIMARY KEY (numero, sku)
);

INSERT INTO clients (client_id, nom) VALUES
    ('SHOP-12', 'TechZone'),
    ('SHOP-7',  'Gadget Store');
