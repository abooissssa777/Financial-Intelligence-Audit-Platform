"""Bringing the books back from a backup file. Used only by the installed Windows program.

A backup may come from someone else, and a PostgreSQL dump can carry any command. So the file is first opened in a database
of its own by a role that can do nothing else. Then this program builds a new database with its own migrations and takes
only the rows. The current books are replaced last, in one step, so a file that turns out unusable never touches them."""

import re
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory
from psycopg import sql
from sqlalchemy import create_engine, make_url

from alembic import command

from .config import get_settings
from .db import get_engine
from .models import Base, LoginSession

READER = "fin_backup_reader"
_KINDS = {"before-reset-": "before_reset", "before-restore-": "before_restore"}


class Unusable(Exception):
    """`code` says why: backup_invalid or backup_newer."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def listed(folder: Path) -> list[dict]:
    """The copies the program keeps, newest first."""
    found = []
    for f in folder.glob("*.dump"):
        kind = next((k for start, k in _KINDS.items() if f.name.startswith(start)), None)
        if kind or re.fullmatch(r"\d{4}-\d\d-\d\d\.dump", f.name):
            s = f.stat()
            found.append({"name": f.name, "kind": kind or "daily", "at": datetime.fromtimestamp(s.st_mtime, UTC), "size": s.st_size})
    return sorted(found, key=lambda x: x["at"], reverse=True)


def _connect(database: str, user: str | None = None, password: str | None = None, **kw) -> psycopg.Connection:
    u = make_url(get_settings().database_url)
    return psycopg.connect(host=u.host, port=u.port, user=user or u.username, password=password or u.password, dbname=database, **kw)


class Restore:
    """`with Restore(...) as r: r.load(); <copy the current books>; r.swap()`. Leaves nothing of its own behind."""

    def __init__(self, dump: Path, migrations: str, pg_restore: Callable[..., int]):
        self.dump, self.pg_restore = dump, pg_restore
        self.name = make_url(get_settings().database_url).database
        self.incoming, self.next, self.old = (f"{self.name}_{x}" for x in ("incoming", "next", "old"))
        self.config = Config()
        self.config.set_main_option("script_location", migrations.replace("%", "%%"))

    def __enter__(self):
        self.admin = _connect("postgres", autocommit=True)
        try:
            self._clean()
        except BaseException:
            self.admin.close()
            raise
        return self

    def __exit__(self, *_):
        try:
            self._clean()
        finally:
            self.admin.close()

    def _run(self, text: str, *names: str) -> None:
        self.admin.execute(sql.SQL(text).format(*map(sql.Identifier, names)))

    def _clean(self) -> None:
        for x in (self.incoming, self.next, self.old):
            self._run("DROP DATABASE IF EXISTS {} WITH (FORCE)", x)
        self._run("DROP ROLE IF EXISTS {}", READER)

    def load(self) -> None:
        """Read the file into a new database. Raises Unusable when it is not a backup this version can read."""
        password = secrets.token_hex(24)
        self.admin.execute(
            sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}").format(sql.Identifier(READER), password)
        )
        self._run("CREATE DATABASE {} OWNER {} TEMPLATE template0", self.incoming, READER)
        u = make_url(get_settings().database_url)
        args = ("-h", u.host, "-p", u.port, "-U", READER, "-d", self.incoming, "--no-owner", "--no-privileges", "--exit-on-error", self.dump)
        if self.pg_restore(*args, password=password):
            raise Unusable("backup_invalid")
        self._run("CREATE DATABASE {} TEMPLATE template0", self.next)
        try:
            with _connect(self.incoming, READER, password) as source:
                self._migrate(self._revision(source))
                with _connect(self.next) as target:
                    self._copy(source, target)
        except (psycopg.Error, ValueError) as e:
            raise Unusable("backup_invalid") from e
        self._migrate("head")

    def _revision(self, source: psycopg.Connection) -> str:
        [[revision]] = source.execute("SELECT version_num FROM alembic_version").fetchall()
        if revision not in {x.revision for x in ScriptDirectory.from_config(self.config).walk_revisions()}:
            raise Unusable("backup_newer")
        return revision

    def _migrate(self, revision: str) -> None:
        engine = create_engine(make_url(get_settings().database_url).set(database=self.next))
        try:
            with engine.connect() as c:
                self.config.attributes["connection"] = c
                command.upgrade(self.config, revision)
        finally:
            engine.dispose()

    def _copy(self, source: psycopg.Connection, target: psycopg.Connection) -> None:
        """Rows only, parents first, so every constraint of this program is checked again on the way in."""
        columns: dict[str, list[str]] = {}
        serial: list[tuple[str, str]] = []
        for table, column, default in target.execute(
            "SELECT table_name, column_name, column_default FROM information_schema.columns WHERE table_schema = 'public' "
            "ORDER BY table_name, ordinal_position"
        ):
            columns.setdefault(table, []).append(column)
            if (default or "").startswith("nextval("):
                serial.append((table, column))
        for table in Base.metadata.sorted_tables:
            if table.name not in columns or table is LoginSession.__table__:  # nobody is signed in to restored books
                continue
            what = sql.SQL("{} ({})").format(sql.Identifier(table.name), sql.SQL(", ").join(map(sql.Identifier, columns[table.name])))
            with (
                source.cursor().copy(sql.SQL("COPY {} TO STDOUT (FORMAT BINARY)").format(what)) as out,
                target.cursor().copy(sql.SQL("COPY {} FROM STDIN (FORMAT BINARY)").format(what)) as into,
            ):
                for chunk in out:
                    into.write(chunk)
        for table, column in serial:
            target.execute(
                sql.SQL("SELECT setval(pg_get_serial_sequence({}, {}), coalesce(max({}), 0) + 1, false) FROM {}").format(
                    table, column, sql.Identifier(column), sql.Identifier(table)
                )
            )
        if not target.execute("SELECT 1 FROM users WHERE is_active LIMIT 1").fetchone():
            raise Unusable("backup_invalid")  # nobody could open the program afterwards

    def swap(self) -> None:
        """Put the new database in place of the current one: both names change in one transaction, or neither does."""
        get_engine().dispose()
        for attempt in range(20):
            try:
                with self.admin.transaction():
                    self.admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = ANY(%s)", [[self.name, self.next]])
                    self._run("ALTER DATABASE {} RENAME TO {}", self.name, self.old)
                    self._run("ALTER DATABASE {} RENAME TO {}", self.next, self.name)
                return
            except psycopg.errors.ObjectInUse:  # a request came in between; it is cut off on the next try
                if attempt == 19:
                    raise
                time.sleep(0.1)
