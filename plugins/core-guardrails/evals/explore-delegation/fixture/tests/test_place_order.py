from shop.adapters.db.memory_repo import MemoryOrderRepo
from shop.application.place_order import PlaceOrder


def test_place_order_saves():
    repo = MemoryOrderRepo()
    order = PlaceOrder(repo)("ABC", 2)
    assert repo.get(order.id) == order
