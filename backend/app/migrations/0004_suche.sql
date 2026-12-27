-- Ein Eintrag je Seite und je Dokument (Titel, Nummer, Beschreibung, Tags).
-- "text" ist vereinheitlicht (klein, Umlaute ausgeschrieben, Trennungen aufgehoben).
CREATE TABLE search_entries (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    version_id  INTEGER REFERENCES versions(id) ON DELETE CASCADE,
    page        INTEGER NOT NULL DEFAULT 0,
    text        TEXT NOT NULL
) STRICT;
CREATE INDEX search_entries_document ON search_entries(document_id, kind);
CREATE INDEX search_entries_version ON search_entries(version_id);

-- Wortteile (ab drei Zeichen)
CREATE VIRTUAL TABLE search_parts USING fts5(
    text, content='search_entries', content_rowid='id', tokenize='trigram'
);
-- Ganze Wörter: kurze Begriffe wie FI, PE, TN und genaue Wortgruppen
CREATE VIRTUAL TABLE search_words USING fts5(
    text, content='search_entries', content_rowid='id', tokenize='unicode61 remove_diacritics 0'
);

CREATE TRIGGER search_insert AFTER INSERT ON search_entries BEGIN
    INSERT INTO search_parts (rowid, text) VALUES (new.id, new.text);
    INSERT INTO search_words (rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER search_delete AFTER DELETE ON search_entries BEGIN
    INSERT INTO search_parts (search_parts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO search_words (search_words, rowid, text) VALUES ('delete', old.id, old.text);
END;

-- Vorhandene PDFs neu verarbeiten: füllt den Suchindex und die Wortpositionen.
UPDATE versions SET status = 'waiting', error = '';
