import uuid

from shop.domain.order import Order
from shop.domain.ports import OrderRepo


class PlaceOrder:
    def __init__(self, repo: OrderRepo) -> None:
        self.repo = repo

    def __call__(self, sku: str, qty: int) -> Order:
        order = Order(str(uuid.uuid4()), sku, qty)
        self.repo.save(order)
        return order
