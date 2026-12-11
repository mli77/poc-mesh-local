"""Service orders : workload Python minimal, sans aucune logique de sécurité.

Authentification, autorisation et quotas sont appliqués par le sidecar Envoy,
à partir des ressources générées depuis apis/orders/api.yaml.
"""

from fastapi import FastAPI, HTTPException, Request

app = FastAPI(title="orders", version="1.0.0")

ORDERS = {
    "1001": {"id": "1001", "customer": "C-042", "amount": 129.90, "status": "shipped"},
    "1002": {"id": "1002", "customer": "C-007", "amount": 54.00, "status": "pending"},
}


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


def _caller(request: Request) -> str | None:
    # En-tête ajouté par Envoy à partir du claim `azp` du JWT validé.
    return request.headers.get("x-client-id")


@app.get("/orders")
def list_orders(request: Request) -> dict:
    return {"caller": _caller(request), "items": list(ORDERS.values())}


@app.get("/orders/{order_id}")
def get_order(order_id: str, request: Request) -> dict:
    order = ORDERS.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return {"caller": _caller(request), "item": order}
