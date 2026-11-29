"""Im Programm eingebauter Entwickler-Ausweis (Patrick 29.11.2026: „Ohne USB-Stick direkt im Programm hinterlegen“).

AUSWEIS ist der signierte Entwickler-Ausweis aus dem Lizenz-Werkzeug (Haken „Für das Programm“), so wie er in der
Datei entwickler.ausweis steht: öffentlicher Inhalt mit Signatur und der Passwort-Tresor (scrypt + AES-GCM). Darin
steht kein Passwort und kein Prüfwert. Damit meldet sich der Entwickler an jeder Installation nur mit seinem Passwort
an, auch nach einer Neuinstallation. Weil jede Installation diese Datei hat, nimmt das Programm sie nur mit einem
Passwort ab 16 Zeichen und einem langsamen Tresor (zugang_ausweis.EINGEBAUT_KDF_N) an. None = aus.
"""
AUSWEIS = None
