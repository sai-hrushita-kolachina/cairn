import pytest

from app.indexer.index import PathError


def test_skips_vendored_dirs(index):
    assert not any("node_modules" in p for p in index.files)
    assert index.stats["files"] == 5


def test_python_symbols_and_methods(index):
    names = {c.qualname for c in index.chunks if c.path == "api/auth.py"}
    assert {"hash_password", "login", "make_token", "SessionManager", "SessionManager.create", "SessionManager.revoke"} <= names
    login = index.find_symbol("login")[0]
    assert login["path"] == "api/auth.py" and login["kind"] == "function"
    assert index.find_symbol("SessionManager.create")[0]["kind"] == "method"


def test_js_symbols(index):
    assert {"addToCart", "totalPrice", "Cart", "formatPrice"} <= set(index.symbols)


def test_search_ranks_relevant_chunk_first(index):
    hits = index.search("validate credentials and return session token")
    assert hits[0]["name"] == "login"
    assert index.search("price formatting dollars")[0]["path"] == "web/format.js"
    assert index.search("camel case total price")[0]["name"] == "totalPrice"


def test_search_filters(index):
    assert all(h["path"].startswith("web/") for h in index.search("price", path_prefix="web/"))


def test_references(index):
    refs = index.find_references("make_token")
    assert {r["path"] for r in refs} == {"api/auth.py"}
    assert any(r["is_definition"] for r in refs)


def test_call_graph(index):
    g = index.call_graph("make_token", "callers")
    assert {"login", "create"} <= set(g["callers"][0])
    g = index.call_graph("login", "callees")
    assert {"get_user", "hash_password", "make_token"} <= set(g["callees"][0])


def test_imports(index):
    assert index.imports_of("web/cart.js")["imports"] == ["web/format.js"]
    assert "web/cart.js" in index.imports_of("web/format.js")["imported_by"]
    assert "api/db.py" in index.imports_of("api/auth.py")["imports"]


def test_read_file_and_path_safety(index):
    r = index.read_file("api/db.py", 1, 2)
    assert r["lines"][0].startswith("USERS") and r["total_lines"] == 5
    with pytest.raises(PathError):
        index.read_file("../../etc/passwd")
    with pytest.raises(PathError):
        index.read_file("nope.py")


def test_list_dir_and_tree(index):
    d = index.list_dir("")
    assert {x["name"] for x in d["dirs"]} == {"api", "web"}
    assert index.tree()["children"][0]["type"] == "dir"


def test_lock_files_are_not_indexed(tmp_path):
    from app.indexer.index import RepoIndex

    (tmp_path / "package-lock.json").write_text('{"lockfileVersion": 3, "packages": {"jwt": "authentication"}}')
    (tmp_path / "app.js").write_text("export function login() { return 1 }\n")
    idx = RepoIndex(tmp_path, "t").build(10_000_000)
    assert list(idx.files) == ["app.js"]
