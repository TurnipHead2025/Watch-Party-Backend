-- Allow longer stage set-layout notes, matching the other large beat text fields.
ALTER TABLE beat
    MODIFY COLUMN set_layout LONGTEXT NULL;
