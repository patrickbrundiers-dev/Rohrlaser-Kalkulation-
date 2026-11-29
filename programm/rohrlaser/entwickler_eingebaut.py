"""Im Programm eingebauter Entwickler-Ausweis (Patrick 29.11.2026: „Ohne USB-Stick direkt im Programm hinterlegen“).

AUSWEIS ist der signierte Entwickler-Ausweis aus dem Lizenz-Werkzeug (Haken „Für das Programm“), so wie er in der
Datei entwickler.ausweis steht: öffentlicher Inhalt mit Signatur und der Passwort-Tresor (scrypt + AES-GCM). Darin
steht kein Passwort und kein Prüfwert. Damit meldet sich der Entwickler an jeder Installation nur mit seinem Passwort
an, auch nach einer Neuinstallation. Weil jede Installation diese Datei hat, nimmt das Programm sie nur mit einem
Passwort ab 16 Zeichen und einem langsamen Tresor (zugang_ausweis.EINGEBAUT_KDF_N) an. None = aus.
"""
# Ausweis EW-2026-0001 (Patrick, ausgestellt 29.11.2026, gültig bis 28.11.2029), Signatur K1 geprüft.
AUSWEIS = {'format': 1,
 'inhalt': {'art': 'entwickler_ausweis',
            'ausweis_id': 'EW-2026-0001',
            'name': 'Patrick',
            'ausgestellt': '2026-11-29',
            'gueltig_bis': '2029-11-28',
            'umgebungen': ['entwicklung', 'produktiv', 'test'],
            'installationen': ['*'],
            'anmelde_schluessel': 'RDHogV/Kk33P50XkhqXJOKuAKozGtsd0VXewJrVz/oM=',
            'schluessel_id': 'K1',
            'rechner': []},
 'signatur': 'yex70buOFi752AYFcA8kYKuVWvKmX97/og7fu2gnFVoNj4TJTY0iJYwSftgV8xO2lNWPJvcTEplLo7Ky2pdtAw==',
 'tresor': {'kdf': 'scrypt',
            'n': 262144,
            'r': 8,
            'p': 1,
            'salz': 'aec1594e1ec85ddf0c6fc3b9a941d320',
            'nonce': '8bde47778815e55707c6c361',
            'daten': 'OFpWj7zDbWgbvdGwmpA17pI91Lh3gWH5aGgxT2QlI0f85asbWzZwdrYhsEK3j7kS',
            'stand': 1,
            'geaendert': '2026-11-29'}}
