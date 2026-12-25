import React, { useEffect, useRef } from 'react';
import { Sparkles, Square } from 'lucide-react';
import PortalMultiSelect from './PortalMultiSelect';

const MARK = { search: '🔎', plan: '🧭', match: '★', note: '!', error: '!', done: '✓', stop: '■' };

function AgentLog({ run }) {
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [run.log.length]);
  return (
    <div className="agent-log" role="log" aria-label="What the agent is doing">
      {run.log.map((l, i) => (
        <div key={i} className={`agent-line ${l.kind}`}><span className="agent-mark">{MARK[l.kind] || '·'}</span>{l.text}</div>
      ))}
      <div ref={end}/>
    </div>
  );
}

export default function AgentStep({ session, portals, onTogglePortal, brief, onBrief, run, busy, searching, aiReady, onRun, onStop, onQuickSearch }) {
  const mine = run.session_id === session.session_id && run.log.length > 0;
  const set = (k, v) => onBrief({ ...brief, [k]: v });

  if (busy) {
    return (
      <section className="card">
        <h2 className="card-title"><span className="spinner-sm"/> {run.step}…</h2>
        <div className="stat-row">
          {[['Fit the role', run.found], ['Read closely', run.judged], ['Good matches', run.good], ['Drafts', run.prepared]].map(([l, v]) => (
            <div className="stat" key={l}><div className="stat-val">{v}</div><div className="stat-lbl">{l}</div></div>
          ))}
        </div>
        <AgentLog run={run}/>
        <button className="btn-small" onClick={onStop}><Square size={12}/> Stop and keep what it found</button>
      </section>
    );
  }

  return (
    <>
      <section className="card">
        <h2 className="card-title"><span className="card-num">02</span> Brief your agent</h2>
        <p className="card-sub">
          It searches for {session.job_titles.join(', ')} in {session.country.replace(/^./, c => c.toUpperCase())}, reads each
          listing, tries other titles if matches are weak, and drafts your best applications. You approve everything.
        </p>
        {session.parse_warning && <p className="note-warn">The AI could not read your resume, so only basic details were found. {session.parse_warning}</p>}
        <label className="field"><span>Must have</span>
          <textarea rows={2} maxLength={600} value={brief.must_have} placeholder="For example: hybrid, product company, at least S$8,000 a month"
            onChange={e => set('must_have', e.target.value)}/></label>
        <label className="field"><span>Avoid</span>
          <textarea rows={2} maxLength={600} value={brief.avoid} placeholder="For example: crypto, contract roles, shift work"
            onChange={e => set('avoid', e.target.value)}/></label>
        <div className="field-grid">
          <label className="field"><span>Good matches to aim for</span>
            <input type="number" min={3} max={25} value={brief.target} onChange={e => set('target', e.target.value)}/></label>
          <label className="field"><span>Applications to draft (up to 5)</span>
            <input type="number" min={0} max={5} value={brief.prepare} onChange={e => set('prepare', e.target.value)}/></label>
        </div>
        <label className="check-row"><input type="checkbox" checked={brief.daily} onChange={e => set('daily', e.target.checked)}/>
          <span>Look for new jobs once a day while JobLark is open</span></label>
      </section>

      <section className="card">
        <h2 className="card-title">Where to look <span className="card-count">{portals.length} selected</span></h2>
        <PortalMultiSelect selected={portals} onToggle={onTogglePortal}/>
      </section>

      {mine && (
        <section className="card"><h2 className="card-title">Last run</h2><AgentLog run={run}/></section>
      )}

      <button className="btn-primary" disabled={!portals.length || searching || !aiReady} onClick={onRun}>
        <Sparkles size={18}/> Let the agent find jobs
      </button>
      {!aiReady && <p className="polling-note">The agent needs an AI service. Set one up in Settings.</p>}
      <button className="btn-ghost" disabled={!portals.length || searching} onClick={onQuickSearch}>
        {searching ? <><span className="spinner-sm"/> Searching…</> : 'Quick search without AI'}
      </button>
    </>
  );
}
