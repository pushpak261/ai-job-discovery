import { useEffect, useRef, useState, type FormEvent } from 'react';
import './semantic-discovery.css';

const api = (import.meta.env.VITE_DISCOVERY_URL || 'http://localhost:8010').replace(/\/$/, '');
const example = [
  { id: 'demo-a', title: 'Backend Engineer', company: 'Ridge Labs (fictional)', location: 'Pune',
    description: 'Build Java REST APIs with Spring Boot and PostgreSQL.', skills: ['Java', 'Spring Boot', 'PostgreSQL'] },
  { id: 'demo-b', title: 'Platform Engineer', company: 'Cedar Cloud (fictional)', location: 'Remote',
    description: 'Operate a container orchestrator and monitor services.', skills: ['Docker', 'Kubernetes'] },
  { id: 'demo-c', title: 'Frontend Engineer', company: 'Birch Web (fictional)', location: 'Remote',
    description: 'Build React dashboards using TypeScript.', skills: ['React', 'TypeScript'] },
];

type Citation = { source_id: string; field: string; start: number; end: number; quote: string };
type Result = {
  id: string; title: string; company: string; location: string; score: number;
  source_ids: string[];
  ranking: { lexical_hybrid: number; semantic_cosine: number };
  evidence: { recommendation: string; cautions: string[] };
  listing_risk: { signals: string[] };
  explanation: { matched_skills: string[]; missing_skills: string[]; citations: Citation[];
    generated_draft?: { summary: string; note: string } };
};
type Ranking = { embedding_model: string; vector_index: string; unique_count: number; results: Result[] };
type Job = { id: string; created: boolean; status_url: string };
type Status = { status: string; result?: Ranking };

async function request<T>(path: string, key: string, signal: AbortSignal, body?: unknown, idempotency?: string): Promise<T> {
  const headers: Record<string, string> = { Authorization: `Bearer ${key}` };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (idempotency) headers['Idempotency-Key'] = idempotency;
  const response = await fetch(api + path, {
    method: body === undefined ? 'GET' : 'POST', headers, signal,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
  if (!response.ok) {
    if (response.status === 401) throw new Error('Invalid ranking service key.');
    if (response.status === 429) throw new Error('Rate limit reached. Try again later.');
    if (response.status === 503) throw new Error('Ranking service or queue unavailable.');
    throw new Error(`Request rejected (HTTP ${response.status}). Check the listing JSON.`);
  }
  return response.json() as Promise<T>;
}

export default function SemanticDiscovery() {
  const [key, setKey] = useState('');
  const [skills, setSkills] = useState('Java, Spring Boot, PostgreSQL');
  const [resume, setResume] = useState('');
  const [listings, setListings] = useState(JSON.stringify(example, null, 2));
  const [queued, setQueued] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [result, setResult] = useState<Ranking | null>(null);
  const controller = useRef<AbortController | null>(null);
  const retry = useRef<{ body: string; id: string; key: string } | null>(null);
  useEffect(() => () => { controller.current?.abort(); }, []);

  async function search(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setStatus('Ranking listings…');
    setResult(null);
    const control = new AbortController();
    controller.current = control;
    try {
      const jobs: unknown = JSON.parse(listings);
      if (!Array.isArray(jobs)) throw new Error('Listing input must be a JSON array.');
      const body = { profile: { skills: skills.split(',').map(s => s.trim()).filter(Boolean), resume_text: resume }, jobs, limit: 20 };
      if (!queued) {
        setResult(await request<Ranking>('/api/v3/shortlist', key, control.signal, body));
      } else {
        const fingerprint = JSON.stringify(body);
        if (!retry.current || retry.current.body !== fingerprint || retry.current.key !== key)
          retry.current = { body: fingerprint, id: crypto.randomUUID(), key };
        const job = await request<Job>('/api/v3/jobs', key, control.signal, body, retry.current.id);
        setStatus('Queued for background ranking…');
        for (let i = 0; i < 60; i++) {
          if (control.signal.aborted) throw new DOMException('Cancelled', 'AbortError');
          const state = await request<Status>(job.status_url, key, control.signal);
          if (state.status === 'done' && state.result) {
            setResult(state.result); retry.current = null; break;
          }
          if (state.status === 'failed') { retry.current = null; throw new Error('Background ranking failed.'); }
          if (i === 59) throw new Error('Job still running. Submit the same input to resume polling.');
          await new Promise(resolve => setTimeout(resolve, 1000));
        }
      }
      setStatus('Ranking complete.');
    } catch (error) {
      setStatus(control.signal.aborted ? 'Polling stopped.' : error instanceof Error ? error.message : 'Unable to rank listings.');
    } finally { setBusy(false); controller.current = null; }
  }

  return <section className="semantic-discovery">
    <header><h1>Semantic discovery</h1><p>Compare listings with the skills you provide. Review cited evidence before acting.</p></header>
    <form className="semantic-form" onSubmit={search}>
      <label>Ranking service key<input type="password" required value={key} onChange={e => setKey(e.target.value)} autoComplete="off" disabled={busy} /></label>
      <label>Profile skills (comma separated)<input value={skills} onChange={e => setSkills(e.target.value)} disabled={busy} /></label>
      <label>Optional synthetic résumé excerpt<textarea value={resume} onChange={e => setResume(e.target.value)} maxLength={12000} rows={3} disabled={busy} /></label>
      <label>Listing JSON<textarea className="semantic-json" value={listings} onChange={e => setListings(e.target.value)} rows={10} spellCheck={false} disabled={busy} /></label>
      <div className="semantic-actions">
        <label className="semantic-check"><input type="checkbox" checked={queued} onChange={e => setQueued(e.target.checked)} disabled={busy} /> Background queue</label>
        <button type="button" onClick={() => setListings(JSON.stringify(example, null, 2))} disabled={busy}>Load sample</button>
        <button type="submit" disabled={busy}>{busy ? 'Working…' : 'Rank listings'}</button>
        {busy && <button type="button" onClick={() => controller.current?.abort()}>Stop polling</button>}
      </div>
      {status && <p role="status">{status}</p>}
    </form>
    {result && <div className="semantic-results">
      <h2>{result.unique_count} unique listings</h2>
      <p>{result.embedding_model} · {result.vector_index}</p>
      {result.results.map(row => <article key={row.id}>
        <div className="semantic-title"><h3>{row.title}</h3><strong>{(row.score * 100).toFixed(1)}% retrieval score</strong></div>
        <p>{row.company} · {row.location || 'Location not specified'} · {row.source_ids.length} source(s)</p>
        <p>Text/skill score {(row.ranking.lexical_hybrid * 100).toFixed(1)}% · Semantic cosine {(row.ranking.semantic_cosine * 100).toFixed(1)}%</p>
        <p><strong>Matching:</strong> {row.explanation.matched_skills.join(', ') || 'None evidenced'}</p>
        <p><strong>Missing:</strong> {row.explanation.missing_skills.join(', ') || 'None listed'}</p>
        {row.evidence.cautions.map(caution => <p className="semantic-caution" key={caution}>{caution}</p>)}
        {row.listing_risk.signals.map(signal => <p className="semantic-caution" key={signal}>{signal}</p>)}
        {row.explanation.citations.map((c, i) => <blockquote key={i}><span>{c.quote}</span><cite>{c.source_id} · {c.field} [{c.start}:{c.end}]</cite></blockquote>)}
        {row.explanation.generated_draft && <p><strong>Generated draft:</strong> {row.explanation.generated_draft.summary} <small>{row.explanation.generated_draft.note}</small></p>}
      </article>)}
    </div>}
  </section>;
}
