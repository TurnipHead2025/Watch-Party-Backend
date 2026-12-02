-- 003: one Watch Party bookmark per profile per production.
--
-- Apply once, with Spring and WPAserver stopped, after taking a backup.
-- Deploy together with the profile-aware Spring/WPAserver code; the old code
-- doesn't send a profile and would fail to create sessions afterwards.
--
-- Existing bookmarks predate profiles and all belong to Sheri, so they're kept
-- and assigned to 'sheri' instead of being reset.
--
-- Verified against the local database on 2026-11-27: the only production-only
-- unique index is uk_watch_party_session_production, and the foreign key
-- FK34jpsdur82m7rr27nw6jsfai2 (production_id -> production.id) relies on it.
-- On another database, check SHOW INDEX FROM watch_party_session first and use
-- its actual index names.
--
-- MySQL DDL commits implicitly. If a step fails, restore from the backup.

ALTER TABLE watch_party_session
    ADD COLUMN profile_id VARCHAR(64) NULL AFTER id;

-- "id > 0" keeps MySQL Workbench's safe-update mode happy.
UPDATE watch_party_session
SET profile_id = 'sheri'
WHERE id > 0 AND profile_id IS NULL;

-- Add the replacement indexes before dropping the one the foreign key uses.
ALTER TABLE watch_party_session
    MODIFY COLUMN profile_id VARCHAR(64) NOT NULL,
    ADD INDEX idx_watch_party_session_production (production_id),
    ADD UNIQUE INDEX uk_watch_party_session_profile_production (profile_id, production_id);

ALTER TABLE watch_party_session
    DROP INDEX uk_watch_party_session_production;

-- Verify: expect profile_id NOT NULL, the two new indexes, the foreign key,
-- and no unique index on production_id alone.
SHOW CREATE TABLE watch_party_session;
SELECT id, profile_id, production_id, current_scene_index, current_beat_index
FROM watch_party_session;
