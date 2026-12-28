-- DDL only. db.migrate() owns the transaction and user_version.
-- The sessions that a logout ended. A row stays until the cookie expires (ends_at, Unix seconds).
CREATE TABLE ended_sessions (
  sid TEXT PRIMARY KEY,
  ends_at INTEGER NOT NULL
) WITHOUT ROWID;
