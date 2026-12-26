-- Read-only research library, built by `vaidh ingest`.
CREATE TABLE IF NOT EXISTS judgments(document_id TEXT PRIMARY KEY, family_id TEXT, title TEXT, decision_date TEXT,
  citations TEXT, bench TEXT, text TEXT, sha256 TEXT);
CREATE TABLE IF NOT EXISTS sentences(document_id TEXT, sentence_id INTEGER, start INTEGER, "end" INTEGER, text TEXT, role TEXT,
  PRIMARY KEY(document_id, sentence_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS annotations(unit_id TEXT, document_id TEXT, source_version TEXT, sha256 TEXT, data TEXT,
  PRIMARY KEY(unit_id, document_id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS chunks(profile TEXT, row_index INTEGER, chunk_id TEXT, document_id TEXT, source_version TEXT,
  source_start INTEGER, source_end INTEGER, text TEXT, PRIMARY KEY(profile, row_index)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS source_mapping(document_id TEXT PRIMARY KEY, data TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(body, profile UNINDEXED, row_index UNINDEXED, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS ingest_report(id INTEGER PRIMARY KEY, report TEXT);
