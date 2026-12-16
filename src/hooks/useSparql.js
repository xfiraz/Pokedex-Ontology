// =============================================
// useSparql.js — Query hook
// =============================================
// Sends the game's queries to a SPARQL endpoint (Fuseki/TriplyDB)
// and returns parsed result rows. All domain data comes from the
// ontology; there is no offline copy. If the endpoint cannot be
// reached the hook throws, and the screen shows an error.
//
//   const { query, loading, error } = useSparql()
//   const rows = await query(someQueryString)
//   // rows[0].name.value, parseInt(rows[0].hp.value), ...

import { useState, useCallback } from 'react'

// ⚙️ Your SPARQL endpoint. Fuseki default shown.
export const SPARQL_ENDPOINT = 'http://localhost:3030/pokedex/sparql'

// Prefixes prepended to every query (so query strings stay clean).
const PREFIXES = `
PREFIX : <http://www.uni-bremen.de/akr/pokedex#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
`

export function useSparql() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const query = useCallback(async (sparqlQuery) => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(SPARQL_ENDPOINT, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/sparql-query',
          'Accept': 'application/sparql-results+json',
        },
        body: PREFIXES + sparqlQuery,
      })
      if (!res.ok) throw new Error(`Endpoint ${res.status} ${res.statusText}`)
      const json = await res.json()
      return json.results.bindings
    } catch (err) {
      setError(err.message)
      throw err
    } finally {
      setLoading(false)
    }
  }, [])

  return { query, loading, error }
}
