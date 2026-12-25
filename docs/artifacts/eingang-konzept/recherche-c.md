# Recherche C: Beeper, Verweise ins Original, Regeln gegenüber Lernen (Teilagent, 25.12.2026)

## Beeper
- Archive (zurück bei Aktivität), Low Priority (stumm, eigener Bereich), Pin, Remind Me (Chat kommt zur Zeit zurück, seit Desktop 4.3.448 auch je Nachricht), Snooze (ausgeblendet bis Zeit). Quellen: https://help.beeper.com/en_US/quick-references/inbox-tips-and-tricks-all-apps-guide , https://help.beeper.com/en_US/beeper-plus/chat-reminders-getting-started-guide , https://help.beeper.com/en_US/android/beeper-android-how-does-inbox-work
- Tasten: Cmd+E archiviert+gelesen, Cmd+Shift+U ungelesen, Cmd+Shift+E alle gelesenen archivieren, Cmd+K Suche, Cmd+Alt+Auf/Ab Chats, Cmd+Shift+H erster Link. Quellen: https://www.beeper.com/changelog/desktop/4.2.367 , https://blog.beeper.com/2023/08/17/power-moves-beepers-keyboard-shortcuts/
- Keine eingebaute KI-Vorsortierung/Zusammenfassung gefunden (wenig abgesichert); Zusammenfassungen von außen über MCP/Desktop-API. https://terachat.co/blog/beeper-review/ , https://www.raycast.com/automattic/beeper

## Verweise ins Original
- Apple Mail: message://%3CMessage-ID%3E öffnet genau die Mail (inoffiziell, Praxis). https://daringfireball.net/linked/2022/08/01/voorhees-shortcut-apple-mail-links
- Gmail Web: https://mail.google.com/mail/u/0/#search/rfc822msgid%3A<ID> (inoffiziell, Kontonummer u/0). https://github.com/enphysoft/search-gmail-using-message-id , https://www.blogbyben.com/2022/05/in-search-of-reliable-gmail-permalink.html
- WhatsApp: https://wa.me/<Nummer> nur Chat. https://faq.whatsapp.com/5913398998672934
- Signal: https://signal.me/#p/+Nummer bzw. sgnl://signal.me/#p/+Nummer nur Chat. https://shkspr.mobi/blog/2023/02/signals-newish-uri-scheme/
- SMS/iMessage: sms:<Nummer> (RFC 5724), kein imessage:-Schema. https://www.rfc-editor.org/rfc/rfc5724.txt
- LinkedIn: linkedin.com/messaging/thread/<id> nicht dokumentiert, teils 404. https://github.com/stickerdaniel/linkedin-mcp-server/issues/703
- Fazit: einzelne Nachricht nur Apple Mail/Gmail; sonst nur der Chat.

## Regeln gegenüber Lernen
- Alrashed (MIT, WWW 2019): Antworten/Weiterleiten/Verschieben/Verweildauer als Stellvertreter für Wichtigkeit, positiv aber persönlich/beruflich verschieden; regelbasiert schlug Basislinie. https://dl.acm.org/doi/fullHtml/10.1145/3308558.3313624
- Gmail Priority Inbox (Aberdeen, Pacovsky, Slater 2010): logistisches Modell je Nutzer + globales; Signale öffnen, antworten, archivieren, löschen, markieren. https://research.google/pubs/the-learning-behind-gmail-priority-inbox/ , https://research.google.com/pubs/archive/36955.pdf
- Outlook Focused lernt aus Verschieben Focused/Other. https://office-watch.com/2026/outlook-focused-inbox-explained/
- Horvitz (CHI 1999), Mixed-Initiative: Schwellen nichts tun / fragen / selbst handeln. https://www.microsoft.com/en-us/research/publication/principles-mixed-initiative-user-interfaces/
- Erklärbarkeit: Gmail "warum wichtig" am Marker; Tintarev & Masthoff 2007 (Transparenz, Scrutability = korrigierbar). https://www.macs.hw.ac.uk/~dwcorne/ACMRecSys07/p203-tintarev.pdf
- Kosten falscher Ausblendung höher als durchgelassener Müll (Spam-Literatur, Gewichte konventionell). https://www.sciencedirect.com/science/article/abs/pii/S0167404806000939 ; Klagen über verlorene Mails in Outlook "Other": https://today.marquette.edu/?p=28596
- Cohen 1996 "Learning Rules that Classify E-Mail" (RIPPER, lesbare Regeln, prüf- und änderbar). https://www.semanticscholar.org/paper/Learning-Rules-that-Classify-E-Mail-Cohen/f02948f2976991bb76419775f303c27fc8afb7b5
- Outlook "Create rule" aus gewählter Mail (Vorschlag, Nutzer bestätigt). https://www.windowscentral.com/how-manage-rules-outlook-and-take-back-your-inbox
