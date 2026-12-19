from typing import Protocol

from shop.domain.order import Order


class OrderRepo(Protocol):
    def save(self, order: Order) -> None: ...
    def get(self, order_id: str) -> Order | None: ...
