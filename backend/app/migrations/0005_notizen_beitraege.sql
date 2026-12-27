CREATE TABLE notes (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    version_id INTEGER NOT NULL REFERENCES versions(id) ON DELETE CASCADE,
    page       INTEGER NOT NULL,
    -- Die Stelle wird über den Text gefunden, nicht über Positionen: so übersteht sie
    -- eine erneute Verarbeitung.
    quote      TEXT NOT NULL DEFAULT '',
    prefix     TEXT NOT NULL DEFAULT '',
    suffix     TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL,
    visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('private', 'all')),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
) STRICT;
CREATE INDEX notes_version ON notes(version_id);

CREATE TABLE articles (
    id           INTEGER PRIMARY KEY,
    parent_id    INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    -- Veröffentlichter Stand (leer, solange nie veröffentlicht)
    title        TEXT NOT NULL DEFAULT '',
    body         TEXT NOT NULL DEFAULT '',
    published_at INTEGER,
    -- Arbeitsstand, wird automatisch gespeichert
    draft_title  TEXT NOT NULL,
    draft_body   TEXT NOT NULL DEFAULT '',
    seq          INTEGER NOT NULL DEFAULT 1,
    created_at   INTEGER NOT NULL,
    updated_at   INTEGER NOT NULL,
    updated_by   TEXT NOT NULL,
    deleted_at   INTEGER
) STRICT;

CREATE TABLE article_revisions (
    id         INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    published  INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    created_by TEXT NOT NULL
) STRICT;
CREATE INDEX article_revisions_article ON article_revisions(article_id);

CREATE TABLE article_tags (
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    tag_id     INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (article_id, tag_id)
) STRICT;

-- Verweise aus veröffentlichten Beiträgen
CREATE TABLE article_links (
    article_id  INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    target_kind TEXT NOT NULL CHECK (target_kind IN ('document', 'article')),
    target_id   INTEGER NOT NULL,
    PRIMARY KEY (article_id, target_kind, target_id)
) STRICT;

-- Für Treffer in Notizen und Beiträgen: deren Nummer
ALTER TABLE search_entries ADD COLUMN ref_id INTEGER;
CREATE INDEX search_entries_ref ON search_entries(kind, ref_id);
