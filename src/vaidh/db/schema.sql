-- Mutable workspace state. Every row that can reach a prompt carries org + matter + visibility.
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, query TEXT, actor_id TEXT, matter_id TEXT, complexity TEXT, route_mode TEXT,
  model_tier TEXT, status TEXT, response_json TEXT, latency_ms REAL, tokens_used INTEGER, model_calls INTEGER DEFAULT 0,
  tool_calls INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS traces(id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, step_index INTEGER, agent_name TEXT, action TEXT,
  input_json TEXT, output_json TEXT, status TEXT, error TEXT, latency_ms REAL, started_at REAL, created_at TEXT);
CREATE INDEX IF NOT EXISTS ix_traces ON traces(request_id, step_index);
CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY, memory_type TEXT, org TEXT, matter_id TEXT, scope TEXT, key TEXT, content TEXT,
  metadata_json TEXT, source_doc_id TEXT, source_version TEXT, authority INTEGER DEFAULT 0, confidence REAL, verified INTEGER,
  status TEXT DEFAULT 'active', superseded_by TEXT, created_at TEXT, last_accessed_at TEXT);
CREATE INDEX IF NOT EXISTS ix_mem ON memories(org, matter_id, status);
CREATE TABLE IF NOT EXISTS memory_tombstones(org TEXT, matter_id TEXT, key TEXT, content_hash TEXT, reason TEXT, created_at TEXT,
  PRIMARY KEY(org, matter_id, key, content_hash));
CREATE TABLE IF NOT EXISTS documents(doc_id TEXT, version TEXT, org TEXT, matter_id TEXT, visibility TEXT, kind TEXT, text TEXT, sha256 TEXT,
  supersedes TEXT, status TEXT DEFAULT 'current', seq INTEGER, metadata_json TEXT, delivered_at TEXT, PRIMARY KEY(doc_id, version));
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(text, doc_id UNINDEXED, version UNINDEXED, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS evidence_records(id TEXT PRIMARY KEY, request_id TEXT, claim_text TEXT, doc_id TEXT, chunk_id TEXT, source_version TEXT,
  start INTEGER, "end" INTEGER, quote TEXT, citation TEXT, verification_status TEXT, confidence REAL, conflict_flag INTEGER, matter_id TEXT,
  visibility TEXT DEFAULT 'team_internal', checks_json TEXT);
CREATE TABLE IF NOT EXISTS matters(id TEXT PRIMARY KEY, org TEXT, title TEXT, status TEXT, access_scope TEXT, metadata_json TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS matter_events(id TEXT PRIMARY KEY, matter_id TEXT, event_type TEXT, source_ref TEXT, payload_json TEXT,
  detected_at TEXT, processed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY, org TEXT, matter_id TEXT, visibility TEXT, severity TEXT, change_type TEXT, summary TEXT,
  affected_json TEXT, evidence_json TEXT, recommended_action TEXT, created_at TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS workflows(id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE, matter_id TEXT, workflow_type TEXT, status TEXT,
  current_step INTEGER, state_json TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS workflow_steps(id TEXT PRIMARY KEY, workflow_id TEXT, idx INTEGER, idempotency_key TEXT UNIQUE, name TEXT, status TEXT,
  attempts INTEGER DEFAULT 0, output_json TEXT, error TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, intent TEXT, org TEXT, matter_id TEXT, visibility TEXT, payload_json TEXT, payload_hash TEXT,
  sources_json TEXT, status TEXT, reason TEXT, owner TEXT, due TEXT, priority TEXT, depends_on TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, workflow_id TEXT, step_id TEXT, action_id TEXT, action_summary TEXT, payload_hash TEXT,
  sources_json TEXT, status TEXT, reviewer TEXT, decision_note TEXT, created_at TEXT, decided_at TEXT);
-- Sandbox "external world": an effect and its receipt commit in one transaction, keyed by action id.
CREATE TABLE IF NOT EXISTS effects(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id TEXT UNIQUE, tool TEXT, matter_id TEXT, payload_json TEXT, actor_id TEXT, committed_at TEXT);
CREATE TABLE IF NOT EXISTS calendar(id TEXT PRIMARY KEY, org TEXT, matter_id TEXT, visibility TEXT, title TEXT, owner TEXT, at TEXT, metadata_json TEXT, status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, org TEXT, matter_id TEXT, visibility TEXT, title TEXT, owner TEXT, due TEXT, status TEXT, source TEXT, metadata_json TEXT);
CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY, org TEXT, matter_id TEXT, visibility TEXT, recipient TEXT, body TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY, org TEXT, matter_id TEXT, visibility TEXT, kind TEXT, version INTEGER, content_json TEXT,
  depends_on TEXT, status TEXT DEFAULT 'current', created_at TEXT);
CREATE TABLE IF NOT EXISTS access_log(id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, actor_id TEXT, resource TEXT, matter_id TEXT, visibility TEXT,
  decision TEXT, reason TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT, event TEXT, detail_json TEXT, created_at TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit_log is append-only'); END;
CREATE TABLE IF NOT EXISTS prompt_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, prompt_name TEXT, version INTEGER, content TEXT, is_active INTEGER,
  parent_version INTEGER, origin TEXT, metrics_json TEXT, created_at TEXT, UNIQUE(prompt_name, version));
CREATE TABLE IF NOT EXISTS eval_runs(id TEXT PRIMARY KEY, suite_name TEXT, prompt_version_id INTEGER, metrics_json TEXT, passed INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS runtime_state(key TEXT PRIMARY KEY, value TEXT);
