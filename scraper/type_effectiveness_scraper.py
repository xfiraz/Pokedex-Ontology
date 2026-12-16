"""
type_effectiveness_scraper.py — scrapt die 18x18 Typ-Effektivitaets-Matrix
von pokemondb.net/type und schreibt sie als TTL (ersetzt den bisher von
Hand eingetragenen Teil von 01_tbox.ttl).

Quelle: https://pokemondb.net/type
Tabelle: <table class="type-table"> -- Zeilen = Angriffstyp, Spalten =
Verteidigungstyp. Jede Datenzelle traegt class="type-fx-cell type-fx-<N>"
mit N in {0, 50, 100, 200} (0%, 50%, 100%, 200%). Nur Abweichungen von
100% (=normale Effektivitaet, wird nicht explizit modelliert) werden als
Property-Assertion geschrieben:

    100%  -> keine Aussage (Default in der Battle-Logik)
    200%  -> :isSuperEffectiveAgainst
     50%  -> :isNotVeryEffectiveAgainst
      0%  -> :hasNoEffectOn

Gegen den aktuellen Stand von akr_ontology_kilic_rajput_v8.ttl geprueft:
120/120 Nicht-Default-Relationen stimmen exakt ueberein (siehe Analyse-Log).

USAGE
-----
    pip install requests beautifulsoup4 rdflib
    python type_effectiveness_scraper.py

OUTPUT
------
    08_type_effectiveness.ttl   (18 Type-Individuen + Effektivitaets-Relationen)
"""

import re
import time
import requests
from bs4 import BeautifulSoup
from rdflib import Graph, Namespace, RDF, RDFS, OWL, Literal

POKEDEX = Namespace("http://www.uni-bremen.de/akr/pokedex#")
URL = "https://pokemondb.net/type"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Educational Project; University of Bremen AKR Course)"
}
CRAWL_DELAY = 1.0

# type-fx-Klasse -> Multiplikator
FX_CLASS_RE = re.compile(r"type-fx-(\d+)")


def to_type_iri(name: str) -> str:
    """'Fighting' -> 'Fighting' (Typnamen sind hier schon PascalCase-clean)."""
    return re.sub(r"[^A-Za-z0-9]", "", name)


def fetch_table() -> BeautifulSoup:
    print(f"Fetching {URL} ...")
    resp = requests.get(URL, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    time.sleep(CRAWL_DELAY)
    soup = BeautifulSoup(resp.text, "html.parser")
    table = soup.find("table", class_="type-table")
    if not table:
        raise RuntimeError("Konnte <table class='type-table'> nicht finden -- "
                            "hat sich das Markup von pokemondb.net geaendert?")
    return table


def parse_matrix(table) -> dict:
    """Liefert dict {AngriffsTyp: {VerteidigungsTyp: multiplier}}."""
    # Abbreviations stehen im <thead>, die vollen Namen im title-Attribut
    header_cells = table.select("thead tr th a")
    defend_types = [a["title"] for a in header_cells]

    matrix = {}
    rows = table.select("tbody tr")
    for row in rows:
        atk_link = row.find("th").find("a")
        atk_type = atk_link.get_text(strip=True)

        cells = row.find_all("td")
        if len(cells) != len(defend_types):
            raise RuntimeError(
                f"Zeile '{atk_type}': {len(cells)} Zellen, aber "
                f"{len(defend_types)} Verteidigungstypen erwartet."
            )

        matrix[atk_type] = {}
        for def_type, td in zip(defend_types, cells):
            classes = td.get("class") or []
            m = None
            for c in classes:
                m = FX_CLASS_RE.match(c)
                if m:
                    break
            if not m:
                raise RuntimeError(f"Keine type-fx-Klasse in Zelle {atk_type}->{def_type}: {td}")
            code = m.group(1)
            mult = {"0": 0, "50": 0.5, "100": 1, "200": 2}.get(code)
            if mult is None:
                raise RuntimeError(f"Unbekannter Multiplikator-Code '{code}' bei {atk_type}->{def_type}")
            matrix[atk_type][def_type] = mult

    return matrix


def build_graph(matrix: dict) -> Graph:
    g = Graph()
    g.bind("", POKEDEX)
    g.bind("owl", OWL)
    g.bind("rdfs", RDFS)

    all_types = sorted(matrix.keys())
    for t in all_types:
        iri = POKEDEX[to_type_iri(t)]
        g.add((iri, RDF.type, POKEDEX.Type))
        g.add((iri, RDF.type, OWL.NamedIndividual))
        g.add((iri, RDFS.label, Literal(t, lang="en")))

    # WICHTIG: Selbst-Typ-Matchups (z.B. Fire->Fire = 0.5, Ghost->Ghost = 2)
    # sind echte, im Original-TTL vorhandene Relationen und werden NICHT
    # uebersprungen -- 11 der 18 Typen haben eine von 1 abweichende
    # Selbst-Effektivitaet (verifiziert gegen akr_ontology_kilic_rajput_v8.ttl).
    n_super = n_notvery = n_none = 0
    for atk, row in matrix.items():
        atk_iri = POKEDEX[to_type_iri(atk)]
        for de, mult in row.items():
            de_iri = POKEDEX[to_type_iri(de)]
            if mult == 2:
                g.add((atk_iri, POKEDEX.isSuperEffectiveAgainst, de_iri))
                n_super += 1
            elif mult == 0.5:
                g.add((atk_iri, POKEDEX.isNotVeryEffectiveAgainst, de_iri))
                n_notvery += 1
            elif mult == 0:
                g.add((atk_iri, POKEDEX.hasNoEffectOn, de_iri))
                n_none += 1
            # mult == 1 (normale Effektivitaet) -> keine Aussage, das ist der Default

    print(f"  {len(all_types)} Type-Individuen")
    print(f"  isSuperEffectiveAgainst:    {n_super}")
    print(f"  isNotVeryEffectiveAgainst:  {n_notvery}")
    print(f"  hasNoEffectOn:              {n_none}")
    print(f"  Gesamt Nicht-Default-Relationen: {n_super + n_notvery + n_none}")
    return g


def main():
    print("=" * 60)
    print("Type-Effectiveness-Matrix Scraper (pokemondb.net/type)")
    print("=" * 60)

    table = fetch_table()
    matrix = parse_matrix(table)
    g = build_graph(matrix)

    output_path = "08_type_effectiveness.ttl"
    g.serialize(destination=output_path, format="turtle")

    print("\n" + "=" * 60)
    print(f"Fertig. {len(g)} Triples geschrieben nach {output_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
