CREATE TABLE documents (
    id                 INTEGER PRIMARY KEY,
    title              TEXT NOT NULL,
    number             TEXT NOT NULL DEFAULT '',
    description        TEXT NOT NULL DEFAULT '',
    -- 1, solange Titel und Nummer nur Vorschläge sind und die Verarbeitung sie ersetzen darf
    auto_title         INTEGER NOT NULL DEFAULT 1,
    current_version_id INTEGER,
    created_at         INTEGER NOT NULL,
    updated_at         INTEGER NOT NULL,
    deleted_at         INTEGER
) STRICT;

-- Eine Ausgabe ist eine unveränderte PDF-Datei.
CREATE TABLE versions (
    id          INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    sha256      TEXT NOT NULL UNIQUE,
    filename    TEXT NOT NULL,
    size        INTEGER NOT NULL,
    issue_date  TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'waiting'
                CHECK (status IN ('waiting', 'processing', 'done', 'error')),
    error       TEXT NOT NULL DEFAULT '',
    pages       INTEGER NOT NULL DEFAULT 0,
    pages_done  INTEGER NOT NULL DEFAULT 0,
    created_at  INTEGER NOT NULL,
    uploaded_by TEXT NOT NULL
) STRICT;
CREATE INDEX versions_document ON versions(document_id);

CREATE TABLE pages (
    version_id INTEGER NOT NULL REFERENCES versions(id) ON DELETE CASCADE,
    number     INTEGER NOT NULL,
    width      REAL NOT NULL,
    height     REAL NOT NULL,
    text       TEXT NOT NULL,
    source     TEXT NOT NULL CHECK (source IN ('pdf', 'ocr')),
    unsure     INTEGER NOT NULL,
    blocks     TEXT NOT NULL,
    -- Wortpositionen aus der Texterkennung, damit Fundstellen auch im Original markiert werden können
    words      TEXT,
    PRIMARY KEY (version_id, number)
) STRICT;

CREATE TABLE tags (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    color TEXT NOT NULL
) STRICT;

CREATE TABLE document_tags (
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (document_id, tag_id)
) STRICT;

CREATE TABLE pins (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, document_id)
) STRICT;

CREATE TABLE opened (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    at          INTEGER NOT NULL,
    PRIMARY KEY (user_id, document_id)
) STRICT;
