# #439 Versionswort – Vorschlag (Entwurf, noch nicht freigegeben)

Bilder: `entwurf.png` (Quelle `entwurf.html`), nur hell, erfundene Namen. Listen: `listen.py`.

## Regel
`zahl = int(kennung[:8], 16)`; `vorn = VORN[zahl % 76]`; `hinten = HINTEN[(zahl // 76) % 77]`; Anzeige `Vorn-Hinten`. 76 × 77 = 5852 Namen.

## Liste 1 vorn, Tiere und Pflanzen (76)
Adler, Aster, Bär, Biber, Biene, Birne, Buche, Dachs, Dahlie, Distel, Drossel, Eibe, Elch, Erle, Falke, Farn, Fenchel, Fink, Flieder, Fuchs, Gans, Gazelle, Gerste, Hafer, Hamster, Hirsch, Hopfen, Igel, Iris, Jasmin, Kamille, Kiwi, Koala, Krabbe, Kranich, Kresse, Lachs, Lavendel, Libelle, Lilie, Linse, Lotos, Mandel, Maulwurf, Maus, Melone, Molch, Muskat, Nessel, Olive, Orchidee, Panda, Papagei, Pelikan, Pfau, Pilz, Pinguin, Quitte, Rettich, Robbe, Roggen, Rübe, Salbei, Sardine, Schaf, Seehund, Senf, Sperber, Tapir, Tomate, Wal, Weizen, Zander, Zebra, Ziege, Zimt

## Liste 2 hinten, Dinge und Orte (77)
Anker, Ballon, Berg, Bogen, Boot, Brise, Brücke, Brunnen, Burg, Dach, Düne, Fackel, Fähre, Fass, Feder, Fenster, Flöte, Floß, Garten, Geige, Gipfel, Glocke, Gondel, Hafen, Harfe, Hügel, Hütte, Insel, Kahn, Kamin, Karte, Kerze, Kompass, Krone, Kugel, Kuppel, Lampe, Laterne, Leiter, Leuchtturm, Lichtung, Lupe, Markt, Mühle, Muschel, Nebel, Ofen, Pfad, Pforte, Pinsel, Quelle, Rakete, Regen, Ring, Sattel, Schiff, Schlitten, Schlüssel, Segel, Sonne, Spiegel, Stern, Steg, Strand, Teich, Teppich, Tor, Trommel, Turm, Uhr, Ufer, Wagen, Welle, Wind, Wolke, Zelt, Zug
