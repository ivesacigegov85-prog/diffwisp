"""Small synthetic review. This never reads or writes a user's repository."""

from .engine import review
from .git import Comparison

BEFORE = {
    "src/checkout.py": """from .storage import store


class Checkout:
    def submit(self, order):
        if not order.items:
            raise ValueError("Empty order")
        return store(order)

    def notify(self, order):
        try:
            order.send_receipt()
        except TimeoutError:
            order.schedule_retry()
""",
    "src/storage.py": """def store(order):
    # TODO: persist the currency
    return order.db.insert(order.id, order.total)
""",
    "src/routes.ts": """import { summary } from "./summary";

export function register(router: Router) {
  router.get("/cart", summary);
  router.get("/orders", listOrders);
}
""",
    "src/summary.ts": "export const summary = (request: Request) => request.cart;\n",
    "README.md": "## Store API\n\n- GET /cart\n- GET /orders\n",
    "tests/test_checkout.py": """import pytest
from src.checkout import Checkout


def test_empty_cart(empty_order):
    with pytest.raises(ValueError):
        Checkout().submit(empty_order)


def test_receipt(order):
    Checkout().notify(order)
    assert order.received
""",
    "pyproject.toml": '[project]\nname = "little-store"\ndependencies = ["httpx"]\n[project.optional-dependencies]\ntest = ["pytest"]\n',
}
AFTER = BEFORE | {
    "src/checkout.py": """from .storage import store


class Checkout:
    def submit(self, order):
        if not order.items:
            raise ValueError("Empty order")
        self.reserve_stock(order)
        return store(order)

    def notify(self, order):
        try:
            order.send_receipt()
        except TimeoutError:
            pass
""",
    "src/storage.py": """def store(order):
    return order.db.insert(order.id, order.total, order.currency)
""",
    "src/routes.ts": """import { summary } from "./summary";

export function register(router: Router) {
  router.get("/cart", summary);
  // TODO: migrate mobile clients
  router.get("/v2/orders", listOrders);
}
""",
    "tests/test_checkout.py": """from src.checkout import Checkout


def test_receipt(order):
    Checkout().notify(order)
    assert order.received
""",
    "pyproject.toml": '[project]\nname = "little-store"\ndependencies = ["httpx", "pydantic"]\n[project.optional-dependencies]\ntest = ["pytest"]\n',
}


def demo(**options):
    comparison = Comparison.memory("little-store", BEFORE, AFTER)
    comparison.before.label = "main"
    comparison.after.label = "feat/checkout"
    return review(comparison, coverage_before=92.4, coverage_after=87.2, **options)
