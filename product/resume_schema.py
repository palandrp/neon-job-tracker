"""Resume attachment schema, independent of the Core runtime."""
SCHEMA = """CREATE TABLE IF NOT EXISTS job_resumes(job_id TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,attachment_id TEXT NOT NULL UNIQUE,filename TEXT NOT NULL,size INTEGER NOT NULL CHECK(size BETWEEN 1 AND 5242880),uploaded_at TEXT NOT NULL,content BLOB NOT NULL CHECK(length(content)=size));"""
