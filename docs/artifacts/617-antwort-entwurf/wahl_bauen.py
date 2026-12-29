"""Baut wahl.html (#617, zweite Runde): Heute | Neue Fassung | Alternative. Erfundene Daten.

Aufruf: python3 wahl_bauen.py <stil.css>  (Stil aus der ersten Fassung der Seite)
"""
import sys

STIL = open(sys.argv[1]).read() + """
.pk{display:flex;gap:6px;margin-top:5px;flex-wrap:wrap}
.pk span{border:1px solid var(--warmli);background:#fff;border-radius:10px;padding:4px 10px;font-size:13px;font-weight:600;color:var(--warmink)}
.karte .pruefen,.karte .zu{margin-bottom:10px}
.pruefen li{margin:7px 0}
.tippe{list-style:none;padding:0!important}
.tippe li{display:flex;justify-content:space-between;gap:8px;background:#fff;border:1px solid var(--warmli);border-radius:10px;padding:7px 10px}
.tippe li b{color:var(--warmink)}
.alles{display:block;text-align:center;border:1px solid var(--warmli);background:#fff;border-radius:10px;padding:6px;font-weight:600;font-size:14px;color:var(--warmink);margin-top:8px}
.fertig{background:var(--tint);border-radius:12px;padding:8px 12px;font-size:14px;color:var(--ac);font-weight:600;display:flex;justify-content:space-between;margin-bottom:10px}
.leer2{background:#fff;border:1px dashed #b9c2bc;border-radius:14px;padding:16px;font-size:14px;color:var(--mu)}
.mark{background:#fbe9c8;border-radius:3px}
body.einzel{width:440px;padding:0}body.einzel .band{padding:16px}body.einzel .raster{grid-template-columns:390px}
body.einzel .weg,body.einzel .kopf,body.einzel #worum,body.einzel #besser,body.einzel #minus,body.einzel #vergleich,body.einzel #empfehlung,body.einzel #bilder>.in>p,body.einzel #bilder h2{display:none}
"""

TEXT = """<div class="text">Hallo Anna,

ich wollte kurz wegen des Thermostats im Bad nachhaken. Können wir das nach euren Betriebsferien noch klären?

Schönen Gruß
Robin</div>"""
KOPF = """<div class="k-kopf">✦ Entwurf von Claude – noch nicht gesendet</div>
<div class="z"><b>An</b>Anna Beispiel</div><div class="z"><b>Betreff</b>Re: Termin</div>"""
PUNKTE = ["Anna fragt, welcher Raum betroffen ist – im Entwurf fehlt die Antwort.",
          "Anna rät, den Regler selbst zurückzusetzen – dazu sagt der Entwurf nichts.",
          "Annas Firma ist bis 3.1. in Betriebsferien – lieber ab 4.1. senden."]
KNOEPFE = """<span class="beleg">1 Nachricht</span>
<div class="kn"><div class="k p v">Senden …</div><div class="k">Bearbeiten</div><div class="k">Verwerfen</div></div>"""


def karte(innen):
    return f'<div class="tel"><div class="karte">{innen}</div></div>'


def neu_block(punkte):
    li = "".join(f'<li>{p}<span class="pk"><span>Im Text ändern</span><span>Stimmt nicht</span></span></li>' for p in punkte)
    return f'<div class="pruefen"><strong>Stimmt das?</strong><ul>{li}</ul></div>'


def alt_block(punkte):
    li = "".join(f'<li><span>{p}</span><b>›</b></li>' for p in punkte)
    return f'<div class="pruefen"><strong>Stimmt das?</strong><ul class="tippe">{li}</ul><span class="alles">Alles geprüft</span></div>'


SENDEN = """<div class="tel"><div class="dunkel"></div><div class="dialog">
<h5>Diese Mail senden?</h5>
<div class="z"><b>Von</b>robin@beispiel.example</div><div class="z"><b>An</b>anna@beispiel.example</div><div class="z"><b>Betreff</b>Re: Termin</div>
<div class="text">Hallo Anna,

ich wollte kurz wegen des Thermostats im Bad nachhaken. Können wir das nach euren Betriebsferien noch klären?

Schönen Gruß
Robin</div>
<p class="klein">Gesendet lässt sie sich nicht zurückholen.</p>
<div class="kn"><div class="k f">Abbrechen</div><div class="k p">Jetzt senden</div></div>
</div></div>"""

BEARBEITEN = """<div class="tel"><div class="karte">
<div class="k-kopf">✦ Entwurf bearbeiten</div>
<div class="z"><b>An</b>Anna Beispiel</div><div class="z"><b>Betreff</b>Re: Termin</div>
<div class="feld">Hallo Anna,

ich wollte kurz wegen des Thermostats im Bad nachhaken. Betroffen ist das Bad oben<i></i>

Schönen Gruß
Robin</div>
<div class="kn"><div class="k">Abbrechen</div><div class="k">Sichern</div><div class="k p v">Senden …</div></div>
</div>
<div class="toast"><span>Entwurf verworfen</span><b>Rückgängig</b></div>
<div class="leer">Noch keine Antwort. <span class="lnk">Antworten</span></div>
</div>"""


def fig(kopf, inhalt, unter, cls=""):
    return f'<figure class="spalte {cls}" style="margin:0"><h4>{kopf}</h4>{inhalt}<figcaption>{unter}</figcaption></figure>'


H = '<span class="h">Heute</span>'
N = '<span>Neu</span>'
A = '<span>Alternative</span>'

ABSCHNITTE = [
    ("1 · Die Karte mit dem Entwurf", [
        fig(H, '<div class="tel"><img src="heute-1-karte-handy.png" alt="Heutige Karte mit sechs Hinweiskästen"></div>',
            "Sechs Kästen unter dem Text, jeder mit „Angenommen, nicht belegt“. Man kann mit ihnen nichts tun.", "c-heute"),
        fig(N + "Je Punkt zwei Knöpfe", karte(KOPF + neu_block(PUNKTE) + TEXT + KNOEPFE),
            "Über dem Text die Frage „Stimmt das?“. Jeder Punkt hat zwei Knöpfe, die sagen, was passiert.", "c-neu"),
        fig(A + "Punkt antippen", karte(KOPF + alt_block(PUNKTE) + TEXT + KNOEPFE),
            "Jeder Punkt ist selbst der Knopf (Pfeil rechts). Darunter ein Knopf „Alles geprüft“ für alle zusammen.", "c-alt"),
    ]),
    ("2 · Wenn ein Punkt nicht stimmt oder fehlt", [
        fig(H, '<div class="leer2">Heute geht dafür nichts: Die Kästen bleiben stehen, bis der Entwurf gesendet oder verworfen ist.</div>',
            "Keine Möglichkeit, einen Hinweis zu verwerfen oder ihn gleich im Text zu beheben.", "c-heute"),
        fig(N + "„Stimmt nicht“ und „Im Text ändern“",
            karte(KOPF + neu_block(PUNKTE[:1] + PUNKTE[2:]) + TEXT + KNOEPFE)
            + '<div class="toast"><span>Punkt ausgeblendet</span><b>Rückgängig</b></div>',
            "Hier wurde beim zweiten Punkt „Stimmt nicht“ getippt: Er ist weg, unten steht „Rückgängig“. "
            "„Im Text ändern“ öffnet den Text zum Bearbeiten (wie in Abschnitt 4).", "c-neu"),
        fig(A + "Tipp öffnet den Text an der Stelle",
            karte('<div class="k-kopf">✦ Entwurf bearbeiten</div>'
                  '<div class="pruefen"><strong>Stimmt das?</strong>Anna fragt, welcher Raum betroffen ist – im Entwurf fehlt die Antwort.</div>'
                  '<div class="feld">Hallo Anna,\n\nich wollte kurz wegen des Thermostats <span class="mark">im Bad</span><i></i> nachhaken. '
                  'Können wir das nach euren Betriebsferien noch klären?\n\nSchönen Gruß\nRobin</div>'
                  '<div class="kn"><div class="k">Abbrechen</div><div class="k">Sichern</div></div>')
            + '<div class="tel" style="margin-top:12px"><div class="karte">' + KOPF
            + '<div class="fertig"><span>✓ Alles geprüft</span><span class="lnk">Punkte zeigen</span></div>' + TEXT + KNOEPFE + '</div></div>',
            "Oben: Tipp auf den ersten Punkt öffnet den Text, die passende Stelle ist markiert, der Punkt steht darüber. "
            "Unten: nach „Alles geprüft“ schrumpft der Block auf eine Zeile.", "c-alt"),
    ]),
    ("3 · Nach „Senden …“: was genau rausgeht", [
        fig(H, '<div class="tel"><img src="heute-2-rueckfrage-handy.png" alt="Heutige Rückfrage vor dem Senden" style="height:520px;object-fit:cover;object-position:bottom"></div>',
            "Kleiner Kasten unter der Karte: nur Empfänger und „von die Keller“, kein Text.", "c-heute"),
        fig(N + "Fenster mit ganzer Mail", SENDEN,
            "Absender, Empfänger, Betreff und der ganze Text. Vorausgewählt ist „Abbrechen“. Offene Punkte halten das Senden nicht auf.", "c-neu"),
        fig(A + "Fenster mit ganzer Mail", SENDEN, "Gleich wie bei der neuen Fassung.", "c-alt"),
    ]),
    ("4 · Bearbeiten, Verwerfen und selbst antworten", [
        fig(H + "nach „Verwerfen“", '<div class="tel"><img src="heute-3-verworfen-handy.png" alt="Heutiges leeres Antwortfeld nach dem Verwerfen"></div>',
            "Der Entwurf ist sofort weg. Das leere Feld bleibt stehen und lässt sich nicht schließen.", "c-heute"),
        fig(N + "Bearbeiten in der Karte", BEARBEITEN,
            "Bearbeiten mit „Abbrechen“ und „Sichern“. Nach „Verwerfen“: „Rückgängig“, danach nur ein Knopf „Antworten“.", "c-neu"),
        fig(A + "Bearbeiten in der Karte", BEARBEITEN, "Gleich wie bei der neuen Fassung.", "c-alt"),
    ]),
]

bilder = "".join(f'<div class="abschnitt"><h3>{t}</h3><div class="raster">{"".join(f)}</div></div>' for t, f in ABSCHNITTE)

SEITE = f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Antwort-Entwurf: Prüfpunkte</title>
<meta name="claude:search" content="Entscheidungsvorlage für die Karte, auf der Claude einen Antwort-Entwurf zeigt. Vergleicht den heutigen Stand mit einer neuen Fassung und einer Alternative dafür, wie man Prüfpunkte zum Entwurf ändert oder wegtippt, mit Bildern vom Handy, Vor- und Nachteilen und einer Empfehlung.">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>{STIL}</style></head><body>

<section class="band kopf"><div class="in">
<p class="klein" style="color:#cfe3db">Antwort-Entwurf von Claude, zweite Runde · gewählt wird im Cockpit</p>
<h1>Empfehlung: die neue Fassung – je Punkt zwei Knöpfe, die sagen, was passiert</h1>
<p style="margin-top:14px">Deine Rückmeldung zur ersten Runde ist eingearbeitet: Überschrift „Stimmt das?“, der Block steht über dem Text, und zu jedem Punkt ist klar, was du tun kannst.</p>
<div class="ziel">
<div class="box"><b>Neu · zwei Knöpfe je Punkt</b>„Im Text ändern“ öffnet den Text zum Bearbeiten. „Stimmt nicht“ blendet den Punkt aus, mit „Rückgängig“.</div>
<div class="box"><b>Alternative · Punkt antippen</b>Ein Tipp auf den Punkt öffnet den Text an der passenden Stelle. Darunter nur „Alles geprüft“.</div>
</div>
<nav class="scroll"><a href="#worum">Worum es geht</a><a href="#besser">In beiden gleich</a><a href="#bilder">Heute, Neu, Alternative</a><a href="#minus">Was wegfällt</a><a href="#vergleich">Vergleich</a><a href="#empfehlung">Empfehlung</a></nav>
</div></section>

<section class="band weiss" id="worum"><div class="in">
<h2>Worum es geht</h2>
<p class="zitat">„Überschrift: Stimmt das? Box über den Text. Aber: Was macht der User, wenn das nicht stimmt? Interaktionsmöglichkeit unklar!“ – dein Kommentar zur ersten Runde</p>
<p>Die Fassungen A und B der ersten Runde sind damit vom Tisch. Geblieben ist das Ziel aus deiner ersten Rückmeldung: Hinweise gut lesbar, klar sichtbar, was gesendet wird, und überall ein Weg zurück. Neu dazu kommt: Bei jedem Punkt muss man sehen, was man damit tun kann.</p>
</div></section>

<section class="band" id="besser"><div class="in">
<h2>Was in beiden Fassungen gleich ist</h2>
<div class="besser">
<div><b>„Stimmt das?“ über dem Text</b>Höchstens drei kurze Punkte, nur zum Inhalt, ohne „Angenommen …“ und ohne Pannen-Meldungen.</div>
<div><b>Senden geht trotzdem</b>Offene Punkte halten das Senden nicht auf. Sie sind Hinweise, keine Sperre.</div>
<div><b>Sendefenster mit ganzer Mail</b>Echte Absenderadresse, Empfänger, Betreff und Text; vorausgewählt „Abbrechen“, gesendet nur mit „Jetzt senden“.</div>
<div><b>Bearbeiten mit Abbrechen und Sichern</b>Der Text wird in der Karte änderbar; „Abbrechen“ lässt den Entwurf, wie er war.</div>
<div><b>Verwerfen mit Rückgängig</b>Danach kein offenes leeres Feld mehr, nur ein Knopf „Antworten“.</div>
<div><b>„1 Nachricht“ bleibt</b>Zeigt, auf welche Mail sich der Entwurf stützt.</div>
</div>
</div></section>

<section class="band weiss" id="bilder"><div class="in">
<h2>Heute, Neu und Alternative nebeneinander</h2>
<p class="klein">Handy, erfundene Beispieldaten (Anna Beispiel, Robin). Auf dem Rechner sieht es gleich aus, die Karte steht dort rechts neben der Unterhaltung.</p>
{bilder}
</div></section>

<section class="band" id="minus"><div class="in">
<h2>Was wegfällt oder schlechter wird</h2>
<div class="minus">
<div><h3>In beiden Fassungen</h3><ul class="liste">
<li>Die Zeile „Im Stil mit … · Stil ansehen“ fällt weg. Passen Anrede oder Gruß nicht, kommt das als ein Punkt.</li>
<li>Die genauen Adressen stehen nur noch im Sendefenster, auf der Karte steht der Name.</li>
<li>„Stimmt nicht“ gilt nur für diesen einen Entwurf. Claude lernt daraus noch nichts; das gehört zum eigenen Vorhaben „Lernen“.</li>
<li>Eine Erinnerung („am 4.1. senden“) gibt es nicht. Der Hinweis auf die Betriebsferien ist ein Punkt wie die anderen.</li></ul></div>
<div><h3>Zusätzlich bei der neuen Fassung</h3><ul class="liste">
<li>Zwei Knöpfe je Punkt machen den Block etwas länger.</li>
<li>„Im Text ändern“ öffnet den Text, springt aber nicht an die passende Stelle.</li></ul></div>
<div><h3>Zusätzlich bei der Alternative</h3><ul class="liste">
<li>Dass ein Punkt antippbar ist, zeigt nur der kleine Pfeil – das war genau die Unklarheit aus deinem Kommentar.</li>
<li>Einen einzelnen falschen Punkt kann man nicht wegtippen, nur alle zusammen mit „Alles geprüft“.</li>
<li>Die passende Stelle im Text zu finden, ist eine Schätzung von Claude und kann danebenliegen.</li></ul></div>
</div>
</div></section>

<section class="band weiss" id="vergleich"><div class="in">
<h2>Neu gegen Alternative</h2>
<div class="vgl">
<div class="zeile t"><div></div><div>Neu</div><div>Alternative</div></div>
<div class="zeile"><div>Was ein Tipp bewirkt</div><div class="gut">steht auf dem Knopf</div><div>nur ein Pfeil als Hinweis</div></div>
<div class="zeile"><div>Ein Punkt stimmt nicht</div><div class="gut">„Stimmt nicht“, mit Rückgängig</div><div>nur „Alles geprüft“ für alle</div></div>
<div class="zeile"><div>Etwas im Text ergänzen</div><div>Text öffnet sich oben</div><div class="gut">Text öffnet sich an der Stelle</div></div>
<div class="zeile"><div>Länge der Karte</div><div>etwas länger</div><div class="gut">kürzer</div></div>
</div>
</div></section>

<section class="band empf" id="empfehlung"><div class="in">
<h2>Empfehlung: die neue Fassung</h2>
<p>Dein Punkt war „Interaktionsmöglichkeit unklar“. Bei der neuen Fassung steht bei jedem Punkt in Worten, was ein Tipp bewirkt, und ein falscher Punkt lässt sich einzeln wegtippen und zurückholen. Die Alternative ist kürzer, verlässt sich aber auf einen kleinen Pfeil und kennt nur „alles oder nichts“.</p>
<p class="klein" style="color:#cfe3db">Nach deiner Wahl wird es in drei Schritten gebaut: zuerst die Punkte mit ihren Knöpfen, dann das Sendefenster, dann Bearbeiten, Verwerfen und Antworten.</p>
</div></section>
<script>{{const n=location.hash.slice(1);if(n==='neu'||n==='alternative'){{document.body.classList.add('einzel');const z=n==='neu'?'c-neu':'c-alt';document.querySelectorAll('.spalte').forEach(e=>{{if(!e.classList.contains(z))e.classList.add('weg')}})}}}}</script>
</body></html>
"""
open("wahl.html", "w").write(SEITE)
