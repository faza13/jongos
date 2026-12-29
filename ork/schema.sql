CREATE TABLE IF NOT EXISTS projects(alias TEXT PRIMARY KEY, root TEXT UNIQUE NOT NULL, mode TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, request_id TEXT NOT NULL, project TEXT NOT NULL REFERENCES projects,
 slice_id TEXT NOT NULL,title TEXT NOT NULL,mode TEXT NOT NULL,depends TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'queued',revision INTEGER NOT NULL DEFAULT 1,attempt_id TEXT,
 phase TEXT DEFAULT '',summary TEXT DEFAULT '',updated_at TEXT NOT NULL,
 UNIQUE(request_id,project,slice_id));
CREATE TABLE IF NOT EXISTS sessions(
 id TEXT PRIMARY KEY,task_id TEXT REFERENCES tasks,root TEXT NOT NULL,base_sha TEXT,terminal TEXT,
 created_ms INTEGER,pid INTEGER,active INTEGER NOT NULL DEFAULT 1,ack INTEGER DEFAULT 0,brief_rev INTEGER DEFAULT 1,brief TEXT DEFAULT '',registered INTEGER DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS one_attempt ON sessions(task_id) WHERE active=1;
CREATE UNIQUE INDEX IF NOT EXISTS one_lead ON sessions(active) WHERE active=1 AND task_id IS NULL;
CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,attempt_id TEXT UNIQUE REFERENCES sessions,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,task_id TEXT,kind TEXT,summary TEXT,at TEXT);
CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY,attempt_id TEXT REFERENCES sessions,task_id TEXT,
 revision INTEGER DEFAULT 1,question TEXT,options TEXT,recommendation TEXT,status TEXT DEFAULT 'open',answer TEXT);
CREATE TABLE IF NOT EXISTS deliveries(id INTEGER PRIMARY KEY, target TEXT NOT NULL REFERENCES sessions,
 event_id INTEGER NOT NULL REFERENCES events,state TEXT DEFAULT 'pending',UNIQUE(target,event_id));
CREATE TABLE IF NOT EXISTS ideas(id TEXT PRIMARY KEY,text TEXT,status TEXT DEFAULT 'new');
CREATE TABLE IF NOT EXISTS grants(task_id TEXT PRIMARY KEY REFERENCES tasks,base_sha TEXT,paths TEXT,checkout TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS items(source TEXT,scope TEXT,external_id TEXT,title TEXT,url TEXT,updated_at TEXT,PRIMARY KEY(source,scope,external_id));
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(session_id TEXT PRIMARY KEY REFERENCES sessions, digest TEXT);
CREATE TABLE IF NOT EXISTS lead_mail(event_id INTEGER PRIMARY KEY REFERENCES events);
CREATE TABLE IF NOT EXISTS integrations(request_id TEXT PRIMARY KEY, digest TEXT, checks TEXT, at TEXT);
-- Store adds the versioned columns transactionally after this v2 baseline.
