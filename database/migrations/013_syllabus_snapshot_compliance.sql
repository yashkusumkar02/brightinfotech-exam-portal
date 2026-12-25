-- Migration 013: Add immutable syllabus snapshot & outdated paper tracking on exams
ALTER TABLE exams ADD COLUMN IF NOT EXISTS syllabus_snapshot JSON NOT NULL DEFAULT '[]';
ALTER TABLE exams ADD COLUMN IF NOT EXISTS papers_outdated BOOLEAN NOT NULL DEFAULT FALSE;
