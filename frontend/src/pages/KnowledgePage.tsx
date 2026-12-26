import { useState, type FormEvent } from "react";
import { get, useLoad } from "../api";
import { Empty, ErrorNote, PageHead } from "../components/ui";
import type { Document, SearchResult } from "../types";

export function KnowledgePage() {
  const { data, error } = useLoad<Document[]>("/knowledge");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searchError, setSearchError] = useState("");

  async function search(event: FormEvent) {
    event.preventDefault();
    setSearchError("");
    try {
      setResults(await get<SearchResult[]>(`/knowledge/search?q=${encodeURIComponent(query.trim())}`));
    } catch (err) {
      setSearchError((err as Error).message);
    }
  }

  return (
    <>
      <PageHead title="Knowledge">
        The documents Maya answers from. Edit them in <code>data/knowledge</code>, then run <code>make ingest</code> and restart.
      </PageHead>
      <form className="decide" onSubmit={(e) => void search(e)}>
        <input type="search" aria-label="Test a question" placeholder="Test a question, e.g. how long is the warranty?" value={query}
          onChange={(e) => { setQuery(e.target.value); if (!e.target.value) setResults(null); }} />
        <button className="button primary" disabled={!query.trim()}>Search</button>
      </form>
      {(error || searchError) && <ErrorNote>{error?.message ?? searchError}</ErrorNote>}

      {results ? (
        <section>
          <h2>Closest passages</h2>
          <p className="muted">The Decider then checks whether these really answer the question.</p>
          <div className="cards">
            {results.map((r) => (
              <article className="card" key={r.id}>
                <div className="card-head">
                  <h3>{r.document} › {r.title}</h3>
                  <span className="muted nowrap">similarity {r.score.toFixed(2)}</span>
                </div>
                <p className="pre">{plain(r.text)}</p>
              </article>
            ))}
          </div>
        </section>
      ) : (
        <section>
          <h2>{data?.length ?? 0} documents</h2>
          {data?.length === 0 && <Empty>No documents are loaded. Run make ingest.</Empty>}
          <div className="docs">
            {data?.map((d) => (
              <details key={d.source}>
                <summary><b>{d.title}</b><span className="muted">{d.passages.length} passages · {d.source}</span></summary>
                {d.passages.map((p) => <div key={p.id}><h4>{p.title}</h4><p className="pre">{plain(p.text)}</p></div>)}
              </details>
            ))}
          </div>
        </section>
      )}
    </>
  );
}

const plain = (text: string) => text.replace(/\*\*/g, "");
