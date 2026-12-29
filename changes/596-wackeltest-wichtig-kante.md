bump: patch

### Verlässlichere Browser-Tests
- #596: Der Test zur grünen Wichtig-Kante liest alle Zeilen der Inbox in einem Zug, nachdem die Liste fertig neu gezeichnet ist; er schlug in Chromium oft fehl, weil er eine schon ersetzte Zeile las.
- #494: Der Test zum Rückfall-Neuladen meldet bei einem Fehlschlag, was die Seite bei der Versionsprüfung sah.
