from shop.adapters.db.memory_repo import MemoryOrderRepo
from shop.adapters.http.server import serve
from shop.application.place_order import PlaceOrder


def run() -> None:
    serve(PlaceOrder(MemoryOrderRepo()))
