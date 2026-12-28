"""An install of version 0.1 (pyscrap) keeps its data after the rename to buril."""

import json

from buril import cli, db, keyfile, keys, owner
from buril.config import settings


def make_old_install() -> str:
    """Write the database of a 0.1 install with one key and an owner. Return the key."""
    data = settings().data_dir
    data.mkdir(mode=0o700)
    path = data / "pyscrap.db"
    db.migrate(path)
    conn = db.connect(path)
    try:
        key = keys.create(conn, "crawler")["key"]
        owner.create(conn, owner.hash_password("correct horse battery"))
    finally:
        conn.close()
    return key


def test_a_new_install_uses_buril_db():
    assert settings().db_path == settings().data_dir / "buril.db"


def test_an_old_install_keeps_its_database_and_its_keys(capsys):
    key = make_old_install()

    assert settings().db_path.name == "pyscrap.db"
    assert cli.main(["key:list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)["data"]["keys"]
    assert [k["name"] for k in listed] == ["crawler"]
    assert key.startswith("psk_")
    conn = db.connect(settings().db_path)
    try:
        assert keys.find(conn, key) is not None
        assert owner.exists(conn)
    finally:
        conn.close()
    assert not (settings().data_dir / "buril.db").exists()


def test_buril_db_wins_when_both_files_exist():
    make_old_install()
    (settings().data_dir / "buril.db").touch()

    assert settings().db_path.name == "buril.db"


def test_the_derived_keys_of_0_1_stay_the_same():
    """The proxy URLs and the session cookies of 0.1 use these keys. A change loses them."""
    key = bytes(range(32))

    assert keyfile.fernet_key(key) == b"dtjktu6U8kTk9ajzMcJKliPzZvD329h4X4T4r-j_A8c="
    assert keyfile.session_key(key).hex() == (
        "1f33d3d890b48d66b2fb105a04069cc0408f006248b956e3026a422a7a6339d7"
    )
