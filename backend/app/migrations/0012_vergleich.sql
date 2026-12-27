-- Eine neue Ausgabe wird erst geprüft: bis zum Ersetzen sehen Leser und Suche sie nicht.
ALTER TABLE versions ADD COLUMN pending INTEGER NOT NULL DEFAULT 0;
