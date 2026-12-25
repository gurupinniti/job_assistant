import React from 'react';

const LABEL = {
  queued: ['Waiting', '#9999BB'], opening: ['Opening', '#7B6FF0'], needs_login: ['Sign in', '#F7C948'],
  needs_you: ['Your turn', '#F7C948'], ready: ['Review and submit', '#F7C948'],
  not_confirmed: ['Did you submit it?', '#F7C948'], submitted: ['Submitted', '#00D68F'],
  skipped: ['Skipped', '#9999BB'], error: ['Problem', '#F0364C'],
};
const date = t => new Date(t * 1000).toLocaleDateString();

export default function ApplyStep({ ids, jobs, documents, apply, duplicates, profile, loading, onStart, onAct, onEditDetails, onReset }) {
  const chosen  = jobs.filter(j => ids.has(j.id));
  const started = chosen.filter(j => apply.items[j.id]);
  const waiting = chosen.filter(j => !apply.items[j.id] && !duplicates.some(d => d.id === j.id));
  const missing = ['first_name', 'last_name', 'email', 'phone'].filter(k => !profile?.[k]);

  return (
    <>
      <section className="card">
        <h2 className="card-title"><span className="card-num">04</span> Apply</h2>
        <p className="card-sub">
          QuickJob Applier opens each job in a browser and fills in what it knows. <strong>It never clicks Submit.</strong> You
          check the form, answer anything left, and submit it on the page.
        </p>
        <div className="details-box">
          <div>
            <strong>{[profile?.first_name, profile?.last_name].filter(Boolean).join(' ') || 'No name yet'}</strong>
            <div className="track-sub">{[profile?.email, profile?.phone, profile?.city].filter(Boolean).join(' · ')}</div>
            {missing.length > 0 && <div className="note-bad">Missing: {missing.join(', ').replace(/_/g, ' ')}</div>}
          </div>
          <button className="btn-small" onClick={onEditDetails}>Edit details</button>
        </div>

        {duplicates.map(d => (
          <div key={d.id} className="apply-item">
            <div className="apply-head"><strong>{d.title}</strong><span className="track-sub">{d.company}</span></div>
            <div className="track-sub">You already applied on {date(d.submitted)}, so this one wasn't opened.</div>
            <div className="apply-actions"><button className="btn-small" onClick={() => onStart([d.id], [d.id])}>Apply again</button></div>
          </div>
        ))}

        {started.map(j => {
          const it = apply.items[j.id];
          const [label, color] = LABEL[it.status] || [it.status, '#9999BB'];
          const live = apply.active === j.id;
          const done = ['submitted', 'skipped', 'error'].includes(it.status);
          return (
            <div key={j.id} className={`apply-item ${live && !done ? 'live' : ''}`}>
              <div className="apply-head">
                <strong>{j.title}</strong><span className="track-sub">{j.company}</span>
                <span className="status-badge" style={{ background: color + '22', color }}>{label}</span>
              </div>
              <div className="apply-msg">{it.message}</div>
              {it.filled.length > 0 && !done && <div className="track-sub">Filled: {it.filled.join(', ')}</div>}
              {it.todo.length > 0 && !done && (
                <div className="todo"><span>Left for you:</span><ul>{it.todo.map(t => <li key={t}>{t}</li>)}</ul></div>
              )}
              <div className="apply-actions">
                {live && !done && <>
                  <button className="btn-small solid" onClick={() => onAct(j.id, 'submitted')}>I submitted it</button>
                  {it.status === 'not_confirmed'
                    ? <button className="btn-small" onClick={() => onAct(j.id, 'reopen')}>Open it again</button>
                    : <button className="btn-small" onClick={() => onAct(j.id, 'refill')}>Fill again</button>}
                </>}
                {!done && <button className="btn-small" onClick={() => onAct(j.id, 'skip')}>
                  {it.status === 'not_confirmed' ? "No, I didn't" : 'Skip'}</button>}
                {it.status === 'error' && <button className="btn-small" onClick={() => onStart([j.id])}>Try again</button>}
              </div>
            </div>
          );
        })}

        {waiting.map(j => (
          <div key={j.id} className="apply-item">
            <div className="apply-head"><strong>{j.title}</strong><span className="track-sub">{j.company}</span></div>
            <div className="track-sub">
              {documents[j.id]
                ? `${documents[j.id].changes ? `Resume with ${documents[j.id].changes} approved changes` : 'Original resume'}${documents[j.id].cover ? ' and cover letter' : ''}`
                : 'Original resume, no cover letter'}
            </div>
          </div>
        ))}

        {waiting.length > 0 && (
          <button className="btn-primary" disabled={loading} onClick={() => onStart(waiting.map(j => j.id))}>
            Open {waiting.length === 1 ? 'this job' : `these ${waiting.length} jobs, one at a time`}
          </button>
        )}
      </section>
      <button className="btn-ghost" onClick={onReset}>Start a new search</button>
    </>
  );
}
