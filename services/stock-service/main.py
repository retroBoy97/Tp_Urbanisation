"""StockService: checks and reserves products in the warehouse. Owns the stock tables of BD Logistique."""
import os

from psycopg.rows import namedtuple_row
from psycopg_pool import ConnectionPool

from common.models import ArticleQuantite, Erreur, ReservationStock, ResultatVerification
from common.service import ApiError, create_app

app = create_app("StockService")
pool = ConnectionPool(os.environ["DATABASE_URL"], kwargs={"row_factory": namedtuple_row})


def find_missing(conn, articles: list[ArticleQuantite], lock: bool = False) -> list[str]:
    """List the products that are unknown or not available in the requested quantity.

    Args:
        conn (Connection): open database connection
        articles (list[ArticleQuantite]): requested products and quantities
        lock (bool): lock the stock rows until the transaction ends (used before reserving)

    Returns:
        list[str]: SKUs that cannot be served, empty if everything is available
    """
    query = "SELECT sku, disponible FROM stock WHERE sku = ANY(%s)" + (" FOR UPDATE" if lock else "")
    disponible = {r.sku: r.disponible for r in conn.execute(query, ([a.sku for a in articles],))}
    return [a.sku for a in articles if disponible.get(a.sku, 0) < a.quantite]


@app.post("/stock/verification", operation_id="checkStock")
def check_stock(demande: ReservationStock) -> ResultatVerification:
    """Check whether an order's products are available, without reserving them.

    Args:
        demande (ReservationStock): the order ID and its products

    Returns:
        ResultatVerification: availability and the list of missing SKUs
    """
    with pool.connection() as conn:
        manquants = find_missing(conn, demande.articles)
    return ResultatVerification(disponible=not manquants, manquants=manquants)


@app.post("/stock/reservations", status_code=201, operation_id="reserveItems",
          responses={409: {"model": Erreur}})
def reserve_items(demande: ReservationStock) -> ReservationStock:
    """Set an order's products aside and decrease the available stock.

    Calling it again for an already reserved order changes nothing.

    Args:
        demande (ReservationStock): the order ID and its products

    Returns:
        ReservationStock: the reservation that was made

    Raises:
        ApiError: 409 STOCK_INSUFFISANT if any product is unknown or short
    """
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM reservations WHERE commande_id = %s",
                        (demande.commandeId,)).fetchone():
            return demande
        manquants = find_missing(conn, demande.articles, lock=True)
        if manquants:
            raise ApiError(409, "STOCK_INSUFFISANT", f"Stock insuffisant : {', '.join(manquants)}")
        cur = conn.cursor()
        cur.executemany("UPDATE stock SET disponible = disponible - %s WHERE sku = %s",
                        [(a.quantite, a.sku) for a in demande.articles])
        cur.executemany("INSERT INTO reservations (commande_id, sku, quantite) VALUES (%s, %s, %s)",
                        [(demande.commandeId, a.sku, a.quantite) for a in demande.articles])
    return demande
