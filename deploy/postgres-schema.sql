CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  name TEXT,
  email TEXT,
  phone TEXT,
  snapshot_json TEXT,
  created_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS versions (
  id TEXT PRIMARY KEY,
  profile_key TEXT NOT NULL,
  profile_name TEXT,
  session_id TEXT,
  target_jd TEXT,
  template TEXT,
  ats_score INTEGER,
  score_json TEXT,
  files_json TEXT,
  resume_json TEXT,
  profile_json TEXT,
  created_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_versions_profile ON versions(profile_key);
CREATE INDEX IF NOT EXISTS idx_versions_created ON versions(created_at DESC);

CREATE TABLE IF NOT EXISTS applications (
  id TEXT PRIMARY KEY,
  version_id TEXT,
  company TEXT,
  position TEXT,
  status TEXT,
  note TEXT,
  created_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ
);