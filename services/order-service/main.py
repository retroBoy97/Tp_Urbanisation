"""OrderService: receives, validates and tracks orders. Owns BD Ventes."""
import os

from psycopg.rows import namedtuple_row
from psycopg_pool import ConnectionPool

from common.models import Article, ChangementStatut, Commande, CreationCommande, Erreur, Statut
from common.service import ApiError, create_app

app = create_app("OrderService")
pool = ConnectionPool(os.environ["DATABASE_URL"], kwargs={"row_factory": namedtuple_row})

NOT_FOUND = {404: {"model": Erreur}}


def read_order(conn, commande_id: str) -> Commande:
    """Load an order and its lines from BD Ventes.

    Args:
        conn (Connection): open database connection
        commande_id (str): order ID, e.g. "CMD-1"

    Returns:
        Commande: the order with its lines, total and current status

    Raises:
        ApiError: 404 INTROUVABLE if the order does not exist
    """
    c = conn.execute(
        "SELECT numero, client_id, adresse, statut, maj_le FROM commandes WHERE commande_id = %s",
        (commande_id,),
    ).fetchone()
    if c is None:
        raise ApiError(404, "INTROUVABLE", f"Commande {commande_id} inconnue")
    lignes = conn.execute(
        "SELECT sku, quantite, prix_unitaire FROM lignes_commande WHERE numero = %s ORDER BY sku",
        (c.numero,),
    ).fetchall()
    articles = [Article(sku=l.sku, quantite=l.quantite, prixUnitaire=l.prix_unitaire) for l in lignes]
    return Commande(
        commandeId=commande_id, clientId=c.client_id, adresse=c.adresse, articles=articles,
        montantTotal=round(sum(a.quantite * a.prixUnitaire for a in articles), 2),
        statut=c.statut, majLe=c.maj_le,
    )


@app.post("/commandes", status_code=201, operation_id="validateOrder")
def validate_order(demande: CreationCommande) -> Commande:
    """Check a new order and store it with its lines (status VALIDEE).

    Args:
        demande (CreationCommande): the merchant's order

    Returns:
        Commande: the stored order with its generated ID and total

    Raises:
        ApiError: 422 DONNEES_INVALIDES if the merchant is unknown
    """
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM clients WHERE client_id = %s", (demande.clientId,)).fetchone() is None:
            raise ApiError(422, "DONNEES_INVALIDES", f"Client {demande.clientId} inconnu")
        numero, commande_id = conn.execute(
            "INSERT INTO commandes (client_id, adresse, statut) VALUES (%s, %s, 'VALIDEE') "
            "RETURNING numero, commande_id",
            (demande.clientId, demande.adresse),
        ).fetchone()
        conn.cursor().executemany(
            "INSERT INTO lignes_commande (numero, sku, quantite, prix_unitaire) VALUES (%s, %s, %s, %s)",
            [(numero, a.sku, a.quantite, a.prixUnitaire) for a in demande.articles],
        )
        return read_order(conn, commande_id)


@app.patch("/commandes/{commande_id}/statut", operation_id="updateOrderStatus",
           responses={**NOT_FOUND, 409: {"model": Erreur}})
def update_order_status(commande_id: str, changement: ChangementStatut) -> Commande:
    """Move an order to its next status in the cycle.

    Args:
        commande_id (str): order ID, e.g. "CMD-1"
        changement (ChangementStatut): the requested status

    Returns:
        Commande: the order with its new status

    Raises:
        ApiError: 404 INTROUVABLE if the order does not exist
        ApiError: 409 TRANSITION_INVALIDE if the status is not the next one
    """
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT statut FROM commandes WHERE commande_id = %s FOR UPDATE", (commande_id,)
        ).fetchone()
        if row is None:
            raise ApiError(404, "INTROUVABLE", f"Commande {commande_id} inconnue")
        attendu = Statut(row.statut).suivant()
        if changement.statut != attendu:
            raise ApiError(409, "TRANSITION_INVALIDE",
                           f"{row.statut} → {changement.statut.value} interdit, statut suivant : {attendu.value if attendu else 'aucun'}")
        conn.execute(
            "UPDATE commandes SET statut = %s, maj_le = now() WHERE commande_id = %s",
            (changement.statut.value, commande_id),
        )
        return read_order(conn, commande_id)


@app.get("/commandes/{commande_id}", operation_id="getOrder", responses=NOT_FOUND)
def get_order(commande_id: str) -> Commande:
    """Return an order and its current status (used by the Gateway for tracking).

    Args:
        commande_id (str): order ID, e.g. "CMD-1"

    Returns:
        Commande: the order with its lines, total and current status

    Raises:
        ApiError: 404 INTROUVABLE if the order does not exist
    """
    with pool.connection() as conn:
        return read_order(conn, commande_id)
