import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FILES = {
    "api/auth.py": '''"""Authentication helpers."""
import hashlib
from .db import get_user


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def login(email: str, password: str):
    """Validate credentials and return a session token."""
    user = get_user(email)
    if user and user["hash"] == hash_password(password):
        return make_token(user)
    return None


def make_token(user):
    return "tok_" + user["email"]


class SessionManager:
    def __init__(self):
        self.sessions = {}

    def create(self, user):
        token = make_token(user)
        self.sessions[token] = user
        return token

    def revoke(self, token):
        self.sessions.pop(token, None)
''',
    "api/db.py": '''USERS = {"a@b.c": {"email": "a@b.c", "hash": "x"}}


def get_user(email):
    return USERS.get(email)
''',
    "web/cart.js": '''import { formatPrice } from "./format";

export function addToCart(cart, item) {
  cart.items.push(item);
  return totalPrice(cart);
}

export const totalPrice = (cart) => {
  return formatPrice(cart.items.reduce((s, i) => s + i.price, 0));
};

export class Cart {
  constructor() { this.items = []; }
}
''',
    "web/format.js": '''export function formatPrice(n) {
  return "$" + n.toFixed(2);
}
''',
    "README.md": "# Shop\nA tiny shop with auth and a cart.\n",
}


@pytest.fixture
def repo_root(tmp_path):
    for rel, text in FILES.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("function junk(){}")
    return tmp_path


@pytest.fixture
def index(repo_root):
    from app.indexer.index import RepoIndex

    return RepoIndex(repo_root, "shop").build(10_000_000)
