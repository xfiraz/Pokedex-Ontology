"""
build_ontology.py — Reproducible ontology build pipeline
========================================================
Rebuilds the final Pokédex ontology from its source parts by
successive RDF graph unions (rdflib), with an orphan check before
each merge.

USAGE
-----
    pip install rdflib
    python build_ontology.py

INPUT FILES (place next to this script)
---------------------------------------
    01_tbox.ttl              TBox: classes, properties, defined classes and the
                             disjointness axiom (hand-built in Protege; the 18
                             Type individuals and the effectiveness matrix
                             come from 08_ below).
    00_declarations_extra.ttl  Extra TBox declarations added later in the
                             project (hasHiddenAbility, LearnedMove,
                             learnsMove, ofMove, learnLevel).
    02_triplydb_abox.ttl     Output of the SPARQL CONSTRUCT (construct_query.rq)
                             against TriplyDB:
                             386 Pokémon with base stats, types, dimensions.
    03_categories.ttl        Starter / Legendary assignments (30 triples,
                             modelled manually).
    04_evolutions.ttl        Output of evolution_scraper.py
    05_abilities.ttl         Output of ability_scraper.py
    06_moves.ttl             Output of move_list_scraper.py
    07_movesets.ttl          Output of moveset_scraper.py
    08_type_effectiveness.ttl  Output of type_effectiveness_scraper.py: the
                             18 Type individuals + the 18x18 effectiveness
                             matrix, scraped from pokemondb.net/type instead
                             of modelled by hand (previously part of
                             01_tbox.ttl).

OUTPUT
------
    ../akr_ontology_final.ttl / .rdf   (repository root)

The script resolves all paths relative to its own location, so it can be
started from any directory. A missing input file aborts the build.
"""

from pathlib import Path
from rdflib import Graph, Namespace, RDF

HERE = Path(__file__).resolve().parent      # pipeline/ -- the input parts
OUT = HERE.parent                           # repository root -- the output

POKEDEX = Namespace("http://www.uni-bremen.de/akr/pokedex#")

# Merge order matters only for readability of the log; graph union is
# commutative. The TBox goes first so the orphan check has a base.
PARTS = [
    ("01_tbox.ttl",             "TBox (classes + properties)"),
    ("00_declarations_extra.ttl", "Additional property/class declarations"),
    ("08_type_effectiveness.ttl", "Type individuals + effectiveness matrix (scraper)"),
    ("02_triplydb_abox.ttl",    "Pokémon ABox (TriplyDB CONSTRUCT)"),
    ("03_categories.ttl",       "Starter / Legendary categories"),
    ("04_evolutions.ttl",       "Evolution chains (scraper)"),
    ("05_abilities.ttl",        "Abilities (scraper)"),
    ("06_moves.ttl",            "Move definitions (scraper)"),
    ("07_movesets.ttl",         "Gen-3 learnsets (scraper)"),
]


def known_pokemon(graph):
    """Every individual that has a nationalNumber = a real Pokémon."""
    return {str(s).split("#")[1] for s in graph.subjects(POKEDEX.nationalNumber, None)}


def referenced_pokemon(graph):
    """Pokémon IRIs referenced by a partial graph, via the properties that
    point at Pokémon individuals."""
    refs = set()
    for prop in (POKEDEX.evolvesTo, POKEDEX.evolvesFrom,
                 POKEDEX.hasAbility, POKEDEX.hasHiddenAbility,
                 POKEDEX.hasMove, POKEDEX.learnsMove,
                 POKEDEX.belongsToCategory):
        for s, o in graph.subject_objects(prop):
            refs.add(str(s).split("#")[1])
    return refs


def main():
    merged = Graph()
    merged.bind("", POKEDEX)

    print("=" * 66)
    print("Building ontology by successive graph union")
    print("=" * 66)

    for filename, description in PARTS:
        part = Graph()
        try:
            part.parse(str(HERE / filename), format="turtle")
        except FileNotFoundError:
            raise SystemExit(f"  !! MISSING: {filename} ({description}) -- build aborted")

        # --- validation: no references to Pokémon that don't exist yet ---
        base = known_pokemon(merged)
        if base:  # skip the check while the ABox isn't loaded yet
            orphans = referenced_pokemon(part) - base
            if orphans:
                print(f"  !! {len(orphans)} orphan reference(s) in {filename}:")
                for o in sorted(orphans)[:10]:
                    print(f"       - {o}")
            else:
                print(f"  ✓ orphan check passed for {filename}")

        before = len(merged)
        merged = merged + part          # <-- the actual merge (set union)
        print(f"  + {filename:<28} {len(part):>6} triples  "
              f"→ total {len(merged):>6}  ({description})")

    # ---------------- derivation: hasMove ----------------
    # :hasMove wird von keinem Scraper geliefert, sondern aus dem Lernset
    # abgeleitet: Pokemon -learnsMove-> LearnedMove -ofMove-> Move.
    # (Gegen v8 geprueft: die Ableitung ergibt exakt die dort vorhandenen
    # 3673 hasMove-Triples, keine Abweichung in beide Richtungen.)
    derived = 0
    for pokemon, lm in list(merged.subject_objects(POKEDEX.learnsMove)):
        for move in merged.objects(lm, POKEDEX.ofMove):
            if (pokemon, POKEDEX.hasMove, move) not in merged:
                merged.add((pokemon, POKEDEX.hasMove, move))
                derived += 1
    print("-" * 66)
    print(f"  = {derived} :hasMove triples derived from learnsMove/ofMove")

    # ---------------- final report ----------------
    print("-" * 66)
    print(f"FINAL: {len(merged)} triples")
    print(f"  Pokémon:     {len(set(merged.subjects(POKEDEX.nationalNumber, None)))}")
    print(f"  Moves:       {len(set(merged.subjects(RDF.type, POKEDEX.Move)))}")
    print(f"  Types:       {len(set(merged.subjects(RDF.type, POKEDEX.Type)))}")
    print(f"  Abilities:   {len(set(merged.subjects(RDF.type, POKEDEX.Ability)))}")
    print(f"  LearnedMove: {len(set(merged.subjects(RDF.type, POKEDEX.LearnedMove)))}")

    # sanity: an IRI must never be both a Move and a Type (the v7→v8 bug)
    moves = set(merged.subjects(RDF.type, POKEDEX.Move))
    types = set(merged.subjects(RDF.type, POKEDEX.Type))
    collisions = moves & types
    print(f"  Move∩Type collisions: {len(collisions)} "
          f"{'(OK)' if not collisions else sorted(str(c) for c in collisions)}")

    merged.serialize(destination=str(OUT / "akr_ontology_final.ttl"), format="turtle")
    merged.serialize(destination=str(OUT / "akr_ontology_final.rdf"), format="xml")
    print("\nWritten: akr_ontology_final.ttl / .rdf (repository root)")


if __name__ == "__main__":
    main()