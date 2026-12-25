"""Bremse je Herkunft (#109, docs/specs/fast/anmeldung-robuster.md): Token-Eimer für die offenen Anmeldeschritte und den
Konnektor, Fehlversuchs-Zähler für Kopplungs-Codes und die Herkunft einer Anfrage.

Alles steht nur im Speicher des Dienstes und beginnt nach einem Neustart neu. Jede Tabelle hält höchstens
`HERKUENFTE_HOECHSTENS` Herkünfte; ruhende Einträge fallen zuerst weg, die am längsten unbenutzten vorn. Ruht keiner,
teilen sich neue Herkünfte einen gemeinsamen Eintrag: lieber zu streng als offen.
"""
from __future__ import annotations

import hashlib
import ipaddress
from collections import OrderedDict, deque
from datetime import datetime, timezone

HERKUENFTE_HOECHSTENS = 10_000
UNBEKANNT = "unbekannt"  # die eine gemeinsame Herkunft für alles Unlesbare
_KOPF = "X-Real-IP"  # setzt der eigene Web-Server aus der Gegenstelle (betrieb/nginx-inbox.conf)


def _adresse(text):
    """Die IP-Adresse aus einem Text; IPv4 in IPv6-Schreibweise zählt als IPv4. Unlesbares ergibt None."""
    if not isinstance(text, str):
        return None
    try:
        adresse = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if adresse.version == 6 and adresse.ipv4_mapped is not None:
        return adresse.ipv4_mapped
    return adresse


def herkunft(gegenstelle, koepfe) -> str:
    """Die Herkunft einer Anfrage. Von der eigenen Maschine (Loopback, der eigene Web-Server) gilt `X-Real-IP`, sonst die
    Gegenstelle der Verbindung; `X-Forwarded-For` wird nie gelesen. IPv6 zählt je /64-Netz, IPv4 je Adresse."""
    adresse = _adresse(gegenstelle)
    if adresse is not None and adresse.is_loopback and _KOPF in koepfe:
        adresse = _adresse(koepfe.get(_KOPF))
    if adresse is None:
        return UNBEKANNT
    if adresse.version == 6:
        return str(ipaddress.IPv6Network((int(adresse) >> 64 << 64, 64)))
    return str(adresse)


def _sekunden(uhr) -> float:
    return uhr().timestamp()


class _Tabelle:
    """Einträge je Herkunft, der zuletzt gebrauchte hinten. `ruhend(eintrag, jetzt)` sagt, welcher wegfallen darf."""

    def __init__(self, neu, ruhend):
        self._eintraege: OrderedDict[str, list] = OrderedDict()
        self._neu, self._ruhend = neu, ruhend
        self._gemeinsam = None  # der Eintrag für neue Herkünfte, wenn die Tabelle voll ist und keiner ruht

    def __len__(self) -> int:
        return len(self._eintraege)

    def eintrag(self, herkunft: str, jetzt: float) -> list:
        eintrag = self._eintraege.get(herkunft)
        if eintrag is not None:
            self._eintraege.move_to_end(herkunft)
            return eintrag
        if len(self._eintraege) >= HERKUENFTE_HOECHSTENS and not self._platz(jetzt):
            if self._gemeinsam is None:
                self._gemeinsam = self._neu(jetzt)
            return self._gemeinsam
        eintrag = self._eintraege[herkunft] = self._neu(jetzt)
        return eintrag

    def _platz(self, jetzt: float) -> bool:
        for schluessel, eintrag in self._eintraege.items():
            if self._ruhend(eintrag, jetzt):
                del self._eintraege[schluessel]  # die Schleife endet hier, das Löschen stört sie nicht
                return True
        return False


class Bremse:
    """Token-Eimer je Herkunft: `vorrat` Aufrufe am Stück, danach `je_minute` Aufrufe je Minute. Gerechnet wird in
    Sechzigsteln eines Aufrufs, damit volle Sekunden ohne Rundung aufgehen."""

    def __init__(self, je_minute: int, vorrat: int, uhr=None):
        self.je_minute, self.vorrat = je_minute, vorrat
        self._uhr = uhr or (lambda: datetime.now(timezone.utc))
        # Eintrag: [Marken in Sechzigsteln, Zeit der letzten Rechnung, ab wann der Eimer wieder voll ist]
        self._tabelle = _Tabelle(lambda jetzt: [vorrat * 60, jetzt, jetzt], lambda e, jetzt: jetzt >= e[2])

    def __len__(self) -> int:
        return len(self._tabelle)

    def erlaubt(self, herkunft: str) -> bool:
        """Verbraucht eine Marke der Herkunft, wenn eine da ist; sonst False (dann zählt der Aufruf nicht)."""
        jetzt = _sekunden(self._uhr)
        eintrag = self._tabelle.eintrag(herkunft, jetzt)
        marken = min(self.vorrat * 60, eintrag[0] + max(0.0, jetzt - eintrag[1]) * self.je_minute)
        frei = marken >= 60
        if frei:
            marken -= 60
        eintrag[0], eintrag[1] = marken, jetzt
        eintrag[2] = jetzt + (self.vorrat * 60 - marken) / self.je_minute
        return frei


class Fehlversuche:
    """Falsche Eingaben je Herkunft: Nach `hoechstens` Fehlern ist die Herkunft `sperre_sekunden` lang gesperrt; danach
    beginnt ihr Zähler neu. Ein Eintrag ohne laufende Sperre ruht und darf wegfallen."""

    def __init__(self, hoechstens: int, sperre_sekunden: float):
        self.hoechstens, self.sperre = hoechstens, sperre_sekunden
        # Eintrag: [Fehler, gesperrt bis (Sekunden) oder None]
        self._tabelle = _Tabelle(lambda jetzt: [0, None], lambda e, jetzt: e[1] is None or jetzt >= e[1])

    def __len__(self) -> int:
        return len(self._tabelle)

    def gesperrt(self, herkunft: str, jetzt: float) -> bool:
        eintrag = self._tabelle.eintrag(herkunft, jetzt)
        if eintrag[1] is not None and jetzt >= eintrag[1]:
            eintrag[0], eintrag[1] = 0, None
        return eintrag[1] is not None

    def fehler(self, herkunft: str, jetzt: float) -> None:
        eintrag = self._tabelle.eintrag(herkunft, jetzt)
        eintrag[0] += 1
        if eintrag[0] >= self.hoechstens:
            eintrag[1] = jetzt + self.sperre


HAEUFUNG_FEHLER = 5  # so viele Fehlanmeldungen derselben Herkunft im Fenster ergeben eine Meldung (#177)
HAEUFUNG_FENSTER = 600  # Sekunden (zehn Minuten)


def kurzwert(herkunft: str) -> str:
    """Kurzwert einer Herkunft zum Entprellen von Meldungen; die Adresse selbst wird nie gespeichert (#177)."""
    return hashlib.sha256(herkunft.encode()).hexdigest()[:12]


class Haeufung:
    """Fehlanmeldungen je Herkunft in einem gleitenden Fenster von `fenster_sekunden`. Ein Eintrag ohne Fehler im
    Fenster ruht und darf wegfallen."""

    def __init__(self, fehler: int, fenster_sekunden: float):
        self.schwelle, self.fenster = fehler, fenster_sekunden
        # Eintrag: Zeitpunkte der Fehler im Fenster, höchstens `schwelle` (mehr braucht die Prüfung nicht)
        self._tabelle = _Tabelle(lambda jetzt: deque(maxlen=fehler), lambda e, jetzt: not e or jetzt - e[-1] > self.fenster)

    def fehler(self, herkunft: str, jetzt: float) -> int:
        """Zählt einen Fehler und gibt die Zahl der Fehler im Fenster zurück (dieser eingeschlossen,
        höchstens die Schwelle)."""
        eintrag = self._tabelle.eintrag(herkunft, jetzt)
        while eintrag and jetzt - eintrag[0] > self.fenster:
            eintrag.popleft()
        eintrag.append(jetzt)
        return len(eintrag)
