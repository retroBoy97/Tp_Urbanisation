-- BD Logistique: warehouse data, owned by StockService

CREATE ROLE stock_user LOGIN PASSWORD 'stock_pwd';

CREATE TABLE stock (
    sku        TEXT PRIMARY KEY CHECK (sku ~ '^SKU-[A-Z0-9-]+$'),
    libelle    TEXT NOT NULL,
    disponible INTEGER NOT NULL CHECK (disponible >= 0)
);

CREATE TABLE reservations (
    commande_id TEXT NOT NULL,
    sku         TEXT NOT NULL REFERENCES stock,
    quantite    INTEGER NOT NULL CHECK (quantite > 0),
    reserve_le  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (commande_id, sku)
);

GRANT SELECT, INSERT, UPDATE ON stock, reservations TO stock_user;

INSERT INTO stock (sku, libelle, disponible) VALUES
    ('SKU-ECOUTEURS',     'Écouteurs Bluetooth',  50),
    ('SKU-CHARGEUR-USBC', 'Chargeur USB-C 65W',  120),
    ('SKU-CLAVIER',       'Clavier mécanique',    30),
    ('SKU-SOURIS',        'Souris sans fil',      80),
    ('SKU-ECRAN-27',      'Écran 27 pouces',       0);
