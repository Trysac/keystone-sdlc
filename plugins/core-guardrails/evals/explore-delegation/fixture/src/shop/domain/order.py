from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    id: str
    sku: str
    qty: int

    def __post_init__(self) -> None:
        if self.qty <= 0:
            raise ValueError("qty must be positive")
