import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import db


def write(directory, name, sql):
    directory.mkdir(exist_ok=True)
    (directory / name).write_text(sql, encoding="utf-8")


def tables(path):
    with db.connect(path) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {row[0] for row in rows}


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "db" / "wiki.sqlite3", tmp_path / "backups", tmp_path / "migrations"


def test_new_database_needs_no_backup(paths):
    database, backups, migrations = paths
    write(migrations, "0001_a.sql", "CREATE TABLE a (x);")
    db.migrate(database, backups, migrations)
    assert tables(database) == {"a"}
    assert not backups.exists()


def test_update_keeps_data_and_backs_up_first(paths):
    database, backups, migrations = paths
    write(migrations, "0001_a.sql", "CREATE TABLE a (x);")
    db.migrate(database, backups, migrations)
    with db.connect(database) as connection:
        connection.execute("INSERT INTO a VALUES (42)")
    write(migrations, "0002_b.sql", "CREATE TABLE b (x);")
    db.migrate(database, backups, migrations)

    with db.connect(database) as connection:
        assert connection.execute("SELECT x FROM a").fetchone()[0] == 42
    [saved] = backups.glob("*.sqlite3")
    assert tables(saved) == {"a"}


def test_failed_update_changes_nothing(paths):
    database, backups, migrations = paths
    write(migrations, "0001_a.sql", "CREATE TABLE a (x);")
    db.migrate(database, backups, migrations)
    write(migrations, "0002_b.sql", "CREATE TABLE b (x);")
    write(migrations, "0003_broken.sql", "THIS IS NOT SQL;")
    with pytest.raises(db.DatabaseError):
        db.migrate(database, backups, migrations)
    assert tables(database) == {"a"}
    with db.connect(database) as connection:
        assert db.schema_version(connection) == 1


def test_failed_backup_stops_the_update(paths):
    database, backups, migrations = paths
    write(migrations, "0001_a.sql", "CREATE TABLE a (x);")
    db.migrate(database, backups, migrations)
    write(migrations, "0002_b.sql", "CREATE TABLE b (x);")
    backups.write_text("eine Datei statt eines Ordners")
    with pytest.raises(db.DatabaseError, match="Sicherung"):
        db.migrate(database, backups, migrations)
    assert tables(database) == {"a"}


def test_database_from_newer_version_is_refused(paths):
    database, backups, migrations = paths
    write(migrations, "0001_a.sql", "CREATE TABLE a (x);")
    db.migrate(database, backups, migrations)
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA user_version = 9")
    connection.close()
    with pytest.raises(db.DatabaseError, match="neueren Version"):
        db.migrate(database, backups, migrations)


def test_shipped_migrations_apply(paths):
    database, backups, _ = paths
    db.migrate(database, backups)
    assert "settings" in tables(database)


def test_connection_can_move_between_request_threads(paths):
    database, backups, _ = paths
    db.migrate(database, backups)
    with db.connect(database) as connection, ThreadPoolExecutor(1) as other_thread:
        query = other_thread.submit(lambda: connection.execute("SELECT 1").fetchone()[0])
        assert query.result() == 1


def test_update_from_an_earlier_version_keeps_the_data(tmp_path):
    """Stand 0.3.0 mit Daten, dann alle neueren Updates: nichts geht verloren."""
    old = tmp_path / "alt"
    old.mkdir()
    for path in sorted(db.MIGRATIONS_DIR.glob("000[1-3]_*.sql")):
        (old / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    database = tmp_path / "wiki.sqlite3"
    db.migrate(database, tmp_path / "backups", old)
    with db.connect(database) as connection:
        connection.execute("INSERT INTO tags (name, color) VALUES ('KNX', '#000000')")

    db.migrate(database, tmp_path / "backups")

    with db.connect(database) as connection:
        assert connection.execute("SELECT name FROM tags").fetchone()["name"] == "KNX"
        assert db.schema_version(connection) == len(db.load_migrations())
    assert list((tmp_path / "backups").glob("vor-update-stand3-*"))
