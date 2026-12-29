bump: patch

### Adressen beim Zusammenführen einzeln wählen
- #415: Die Karte „Dieselbe Person?“ zeigt je Adresse ein Häkchen mit Art und Zahl der Unterhaltungen; Sammeladressen einer Firma sind nicht angehakt. Der Knopf heißt „{n} Adressen zusammenführen“. Nicht angehakte Adressen werden ein eigener Kontakt, das Paar gilt als getrennt. Schnittstelle: `POST /api/vorschlaege/{id}/annehmen` nimmt `{"ohne": [{art, wert}]}`.
