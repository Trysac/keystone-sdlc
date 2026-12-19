from shop.adapters.db.memory_repo import MemoryOrderRepo
from shop.application.place_order import PlaceOrder

if __name__ == "__main__":
    PlaceOrder(MemoryOrderRepo())("DEMO", 1)
