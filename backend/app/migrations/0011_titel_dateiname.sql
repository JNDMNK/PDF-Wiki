-- Titel wieder auf den Dateinamen setzen. Von Hand geänderte (auto_title = 0) bleiben.
UPDATE documents SET title = coalesce((
    SELECT CASE
        WHEN lower(filename) LIKE '%.pdf' AND length(filename) > 4
            THEN substr(filename, 1, length(filename) - 4)
        ELSE filename
    END
    FROM versions WHERE versions.id = documents.current_version_id
), title)
WHERE auto_title = 1;
