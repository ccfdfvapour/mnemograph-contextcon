-- Local projection/outbox. These tables never change the temporal engine's tables.
CREATE TABLE IF NOT EXISTS meko_packs (
 target TEXT NOT NULL, scope TEXT NOT NULL, remote_id TEXT NOT NULL,
 PRIMARY KEY(target,scope)
);
CREATE TABLE IF NOT EXISTS meko_links (
 target TEXT NOT NULL, event_id TEXT NOT NULL, datapack_id TEXT NOT NULL,
 memory_id TEXT NOT NULL, promoted INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(target,event_id)
);
CREATE TABLE IF NOT EXISTS meko_imports (
 target TEXT NOT NULL, remote_key TEXT NOT NULL, event_id TEXT NOT NULL,
 PRIMARY KEY(target,remote_key)
);
CREATE TABLE IF NOT EXISTS meko_promotions (
 id TEXT PRIMARY KEY, namespace TEXT NOT NULL, event_id TEXT NOT NULL UNIQUE,
 shared_event_id TEXT NOT NULL, reviewer TEXT NOT NULL, verification TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meko_traces (
 id TEXT PRIMARY KEY, namespace TEXT NOT NULL, operation TEXT NOT NULL,
 summary TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meko_trace_sync (
 target TEXT NOT NULL, trace_id TEXT NOT NULL, conversation_id TEXT NOT NULL,
 PRIMARY KEY(target,trace_id)
);
CREATE TABLE IF NOT EXISTS meko_deletions (
 target TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY(target,path)
);
