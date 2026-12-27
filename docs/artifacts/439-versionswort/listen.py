VORN = ("Adler Aster Bär Biber Biene Birne Buche Dachs Dahlie Distel Drossel Eibe Elch Erle Falke Farn Fenchel Fink Flieder "
        "Fuchs Gans Gazelle Gerste Hafer Hamster Hirsch Hopfen Igel Iris Jasmin Kamille Kiwi Koala Krabbe Kranich Kresse Lachs "
        "Lavendel Libelle Lilie Linse Lotos Mandel Maulwurf Maus Melone Molch Muskat Nessel Olive Orchidee Panda Papagei Pelikan "
        "Pfau Pilz Pinguin Quitte Rettich Robbe Roggen Rübe Salbei Sardine Schaf Seehund Senf Sperber Tapir Tomate Wal Weizen "
        "Zander Zebra Ziege Zimt").split()
HINTEN = ("Anker Ballon Berg Bogen Boot Brise Brücke Brunnen Burg Dach Düne Fackel Fähre Fass Feder Fenster Flöte Floß Garten "
          "Geige Gipfel Glocke Gondel Hafen Harfe Hügel Hütte Insel Kahn Kamin Karte Kerze Kompass Krone Kugel Kuppel Lampe "
          "Laterne Leiter Leuchtturm Lichtung Lupe Markt Mühle Muschel Nebel Ofen Pfad Pforte Pinsel Quelle Rakete Regen Ring "
          "Sattel Schiff Schlitten Schlüssel Segel Sonne Spiegel Stern Steg Strand Teich Teppich Tor Trommel Turm Uhr Ufer Wagen "
          "Welle Wind Wolke Zelt Zug").split()
if __name__ == "__main__":
    for n, l in (("VORN", VORN), ("HINTEN", HINTEN)):
        print(n, len(l), "doppelt:", {w for w in l if l.count(w) > 1})
    print(len(VORN) * len(HINTEN), set(VORN) & set(HINTEN))
    def name(k):
        z = int(k[:8], 16); return f"{VORN[z % len(VORN)]}-{HINTEN[(z // len(VORN)) % len(HINTEN)]}"
    print(name("3f9a1c5e7b20"), name("000000000000"), name("ffffffffffff"))
