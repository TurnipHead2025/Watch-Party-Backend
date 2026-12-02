-- Run once against an existing Watch Party database with the legacy session column.
ALTER TABLE beat
    MODIFY COLUMN set_layout VARCHAR(255) NULL AFTER id,
    MODIFY COLUMN lighting VARCHAR(255) NULL AFTER set_layout,
    MODIFY COLUMN blocking LONGTEXT NULL AFTER lighting,
    MODIFY COLUMN content LONGTEXT NULL AFTER blocking,
    MODIFY COLUMN beat_number INT NOT NULL AFTER content,
    MODIFY COLUMN scene_id BIGINT NULL AFTER beat_number;

ALTER TABLE watch_party_session
    DROP COLUMN is_playing;
