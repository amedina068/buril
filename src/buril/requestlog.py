"""The request log. run_scrape puts one row on a bounded queue on every exit.

One writer task inserts the rows through the write executor, so a scrape never
waits for the database. A row that is lost (a full queue or a failed insert) is counted and logged.
"""

import asyncio
import logging
import sqlite3
import time
from datetime import timedelta
from functools import partial
from typing import Any
from urllib.parse import urlsplit

from . import clock
from .config import settings
from .db import Database
from .redact import redact

log = logging.getLogger("buril")

QUEUE_SIZE = 10_000
BATCH_SIZE = 100
BATCH_WINDOW = 1.0  # seconds that a batch stays open after its first row
WARN_EVERY = 60.0  # seconds between two warnings about a full queue
COLUMNS = [
    "created_at",
    "key_id",
    "key_label",
    "host",
    "url",
    "render_js",
    "transport",
    "proxy_id",
    "status",
    "kind",
    "duration_ms",
    "bytes",
    "error",
]
# Stdlib SQLite has no DELETE ... LIMIT, so the purge deletes by id.
PURGE_CHUNK = 5000
PURGE = (
    "DELETE FROM request_log WHERE id IN (SELECT id FROM request_log"  # noqa: S608 (a constant)
    f" WHERE created_at < ? ORDER BY created_at LIMIT {PURGE_CHUNK})"
)
INSERT = f"INSERT INTO request_log ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})"  # noqa: S608 (constants)


class _Writer:
    def __init__(self, database: Database, size: int) -> None:
        self.database = database
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(size)
        self.dropped = 0
        self.not_warned = 0  # The rows that the full queue lost since the last warning.
        self.quiet_until = 0.0
        self.draining = False
        self.tasks = [asyncio.create_task(self._write_loop()), asyncio.create_task(self._purge())]

    def lose(self) -> None:
        """Count a row that the full queue lost."""
        self.dropped += 1
        self.not_warned += 1
        self.warn()

    def warn(self, *, now: bool = False) -> None:
        """Log the lost rows at most one time each minute, so a full queue cannot fill the log."""
        if self.not_warned and (now or time.monotonic() >= self.quiet_until):
            log.warning("the request log queue was full, so the log lost %d rows", self.not_warned)
            self.not_warned = 0
            self.quiet_until = time.monotonic() + WARN_EVERY

    async def _purge(self) -> None:
        while True:
            try:
                await purge(self.database, settings().log_retention_days)
            except Exception as exc:  # noqa: BLE001 - the loop logs the error and goes on
                log.error("the request log purge failed: %s", _reason(exc))
            await asyncio.sleep(3600)

    async def _write_loop(self) -> None:
        while True:
            # A batch stays open for 1 s or 100 rows. drain() closes it at once.
            batch = [await self.queue.get()]
            closes = time.monotonic() + BATCH_WINDOW
            while len(batch) < BATCH_SIZE and time.monotonic() < closes and not self.draining:
                if self.queue.empty():
                    await asyncio.sleep(0.05)
                else:
                    batch.append(self.queue.get_nowait())
            try:
                await self.database.write(partial(_insert, batch=batch))
            except Exception:  # noqa: BLE001 (the retry logs each row that it loses)
                await self._insert_one_by_one(batch)
            for _ in batch:
                self.queue.task_done()
            self.warn()

    async def _insert_one_by_one(self, batch: list[dict[str, Any]]) -> None:
        """Retry each row in its own transaction, so one bad row loses only itself."""
        for row in batch:
            try:
                await self.database.write(partial(_insert, batch=[row]))
            except Exception as exc:  # noqa: BLE001 - one bad row loses only itself
                self.dropped += 1
                log.error("the request log lost one row: %s", _reason(exc))


def _reason(exc: Exception) -> str:
    """The first line of the error, redacted. A traceback can hold a secret."""
    return redact((str(exc) or type(exc).__name__).splitlines()[0])


def _insert(conn: sqlite3.Connection, batch: list[dict[str, Any]]) -> None:
    conn.executemany(INSERT, [[row[name] for name in COLUMNS] for row in batch])
    # The newest row of each key wins, so each key gets one update.
    used = {row["key_id"]: row["created_at"] for row in batch if row["key_id"] is not None}
    conn.executemany(
        "UPDATE api_keys SET last_used_at = ? WHERE id = ?", [(at, id_) for id_, at in used.items()]
    )


async def purge(database: Database, days: int) -> int:
    """Delete the rows older than `days`. Each chunk commits, so the writer waits little."""
    cutoff = clock.iso(clock.now() - timedelta(days=days))
    total = 0
    while True:
        deleted = await database.write(lambda conn: conn.execute(PURGE, (cutoff,)).rowcount)
        total += deleted
        if deleted < PURGE_CHUNK:
            return total
        # A pause between chunks lets the CLI and the other writers get the lock.
        await asyncio.sleep(0.05)


_writer: _Writer | None = None


def start(database: Database, size: int = QUEUE_SIZE) -> None:
    global _writer
    _writer = _Writer(database, size)


def put(row: dict[str, Any]) -> None:
    """Queue one row and never wait. With no writer, for example in a unit test, do nothing."""
    if _writer is None:
        return
    # "example.com." is the same host. The log filter also removes the dot.
    host = (urlsplit(row["url"]).hostname or "").rstrip(".")
    row = {**row, "url": redact(row["url"]), "error": redact(row["error"]), "host": host}
    try:
        _writer.queue.put_nowait({**row, "created_at": clock.iso(clock.now())})
    except asyncio.QueueFull:
        _writer.lose()


def dropped() -> int:
    return _writer.dropped if _writer else 0


async def drain(timeout: float = 5) -> None:
    """Wait until the writer has handled each queued row."""
    if _writer is not None:
        _writer.draining = True
        try:
            await asyncio.wait_for(_writer.queue.join(), timeout)
        finally:
            _writer.draining = False


async def stop(timeout: float = 5) -> None:
    """Drain the queue for up to `timeout` seconds, then stop the writer."""
    global _writer
    if _writer is None:
        return
    try:
        await drain(timeout)
    except TimeoutError:
        log.warning("the request log lost %d rows at shutdown", _writer.queue.qsize())
    _writer.warn(now=True)
    for task in _writer.tasks:
        task.cancel()
    await asyncio.gather(*_writer.tasks, return_exceptions=True)
    _writer = None
