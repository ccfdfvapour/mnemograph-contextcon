PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS events (
 id TEXT PRIMARY KEY, namespace TEXT NOT NULL, session_id TEXT NOT NULL,
 content TEXT NOT NULL, occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL,
 consolidated INTEGER NOT NULL DEFAULT 0, metadata TEXT NOT NULL, supplied_facts TEXT
);
CREATE INDEX IF NOT EXISTS events_namespace ON events(namespace, recorded_at);
CREATE TABLE IF NOT EXISTS working (
 event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
 namespace TEXT NOT NULL, inserted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assertions (
 id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
 namespace TEXT NOT NULL, subject TEXT NOT NULL, subject_key TEXT NOT NULL,
 predicate TEXT NOT NULL, object TEXT NOT NULL, object_key TEXT NOT NULL,
 valid_from TEXT NOT NULL, valid_to TEXT, recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS assertions_pair ON assertions(namespace, subject_key, predicate);
CREATE TABLE IF NOT EXISTS edges (
 revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
 assertion_id TEXT NOT NULL REFERENCES assertions(id) ON DELETE CASCADE,
 namespace TEXT NOT NULL, subject TEXT NOT NULL, subject_key TEXT NOT NULL,
 predicate TEXT NOT NULL, object TEXT NOT NULL, object_key TEXT NOT NULL,
 event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
 valid_from TEXT NOT NULL, valid_to TEXT, recorded_from TEXT NOT NULL, recorded_to TEXT,
 superseded_by TEXT
);
CREATE INDEX IF NOT EXISTS edges_temporal ON edges(namespace, recorded_from, recorded_to, valid_from, valid_to);
CREATE VIRTUAL TABLE IF NOT EXISTS event_fts USING fts5(event_id UNINDEXED, namespace UNINDEXED, content, tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS event_search_insert AFTER INSERT ON events BEGIN
 INSERT INTO event_fts(event_id, namespace, content) VALUES (new.id, new.namespace, new.content || ' ' || COALESCE(new.supplied_facts,''));
END;
CREATE TRIGGER IF NOT EXISTS event_search_delete AFTER DELETE ON events BEGIN
 DELETE FROM event_fts WHERE event_id = old.id;
END;
CREATE TABLE IF NOT EXISTS benchmark_runs (
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, result TEXT NOT NULL
);
