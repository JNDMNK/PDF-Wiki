-- Eine Seite ohne Fließtext brach die ganze Verarbeitung ab: Fehlgeschlagenes erneut versuchen.
UPDATE versions SET status = 'waiting', error = '' WHERE status = 'error';
