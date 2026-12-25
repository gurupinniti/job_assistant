import React, { useEffect, useState } from 'react';
import { ExternalLink, CheckSquare, Square, ChevronDown, ChevronUp, Eye, BookOpen, Building2, TrendingUp } from 'lucide-react';
import { documentPdfUrl, errorText, getStudyPlan, resumePdfUrl } from '../api/client';

const PORTAL_COLORS = {
  LinkedIn: '#0077B5', Indeed: '#003A9B', JobStreet: '#E4002B',
  MyCareersFuture: '#0066CC', Naukri: '#FF7555', Seek: '#00ACC1',
  Glassdoor: '#0CAA41', Adzuna: '#E85B3A', 'Company sites': '#00B8A9', RemoteOK: '#4ADE80',
  Arbeitnow: '#6366F1', TheMuse: '#FF6B9D', default: '#5B4FE9',
};

const PRIORITY_COLOR = { high: '#F0364C', medium: '#F7C948', low: '#00D68F' };

// ── Score ring ────────────────────────────────────────────────
function ScoreRing({ score }) {
  if (score == null) return <div className="score-ring-wrap"><span style={{fontSize:'0.7rem',color:'#6B6B8A'}}>—</span></div>;
  const color  = score >= 70 ? '#00D68F' : score >= 45 ? '#F7C948' : '#F0364C';
  const r = 20, circ = 2 * Math.PI * r;
  const offset = circ - (score / 100) * circ;
  return (
    <div className="score-ring-wrap" title={`${score}% match`}>
      <svg width="52" height="52" viewBox="0 0 52 52">
        <circle cx="26" cy="26" r={r} fill="none" stroke="#1C1C35" strokeWidth="5"/>
        <circle cx="26" cy="26" r={r} fill="none" stroke={color} strokeWidth="5"
          strokeDasharray={circ} strokeDashoffset={offset} strokeLinecap="round"
          transform="rotate(-90 26 26)" style={{transition:'stroke-dashoffset 0.6s ease'}}/>
      </svg>
      <span className="score-ring-label" style={{ color }}>{score}%</span>
    </div>
  );
}

// ── Study Plan tab ────────────────────────────────────────────
function StudyPlanTab({ job, sessionId }) {
  const [plan, setPlan]   = useState(null);
  const [error, setError] = useState(null);
  const load = () => {
    setError(null);
    getStudyPlan(sessionId, job.id).then(setPlan).catch(e => setError(errorText(e)));
  };
  useEffect(load, [job.id, sessionId]); // eslint-disable-line

  if (error) return <div className="study-empty"><div className="modal-error">{error}</div><button className="study-retry-btn" onClick={load}>Try again</button></div>;
  if (!plan) return <div className="study-empty"><span className="spinner-sm"/> Writing your study plan…</div>;
  const activePlan = plan;

  return (
    <div className="study-plan-wrap">
      {/* Company overview */}
      {activePlan.company_overview && (
        <div className="study-company-card">
          <div className="study-section-title"><Building2 size={14}/> About the Company</div>
          <p className="study-company-text">{activePlan.company_overview}</p>
          <div className="study-company-meta">
            {activePlan.industry    && <span className="study-meta-chip">🏭 {activePlan.industry}</span>}
            {activePlan.company_size && <span className="study-meta-chip">👥 {activePlan.company_size}</span>}
          </div>
          {activePlan.role_highlights?.length > 0 && (
            <div className="study-highlights">
              {activePlan.role_highlights.map((h, i) => (
                <div key={i} className="study-highlight-item">✦ {h}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Skills to learn */}
      {activePlan.missing_skills_to_learn?.length > 0 && (
        <div className="study-missing-skills">
          <div className="study-section-title"><TrendingUp size={14}/> Skills Gap to Close</div>
          <div className="study-skills-chips">
            {activePlan.missing_skills_to_learn.map(s => (
              <span key={s} className="study-skill-chip missing">{s}</span>
            ))}
          </div>
        </div>
      )}

      {/* Study plan */}
      <div className="study-section-title" style={{marginTop:16}}>
        <BookOpen size={14}/> Your Focused Study Plan
      </div>
      <p className="study-plan-note">Learn these in order — highest priority first:</p>

      <div className="study-items">
        {(activePlan.study_plan || []).map((item, i) => (
          <div key={i} className="study-item">
            <div className="study-item-rank"
              style={{background: PRIORITY_COLOR[item.priority] + '22',
                      color: PRIORITY_COLOR[item.priority],
                      border: `1px solid ${PRIORITY_COLOR[item.priority]}44`}}>
              #{item.rank}
            </div>
            <div className="study-item-body">
              <div className="study-item-topic">{item.topic}</div>
              <div className="study-item-why">{item.why}</div>
              {item.resources?.length > 0 && (
                <div className="study-resources">
                  {item.resources.slice(0,3).map(r => (
                    <span key={r} className="study-resource-chip">{r}</span>
                  ))}
                </div>
              )}
            </div>
            <span className="study-priority-badge"
              style={{background: PRIORITY_COLOR[item.priority] + '22',
                      color: PRIORITY_COLOR[item.priority]}}>
              {item.priority}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Review modal: the user approves every change ──────────────
function ReviewModal({ preview, sessionId, onApprove, onRetry, onClose }) {
  const { job, data, loading, error } = preview;
  const [tab, setTab]             = useState('changes');
  const [accepted, setAccepted]   = useState(new Set());
  const [cover, setCover]         = useState('');
  const [useCover, setUseCover]   = useState(false);
  const [version, setVersion]     = useState(0);
  const [result, setResult]       = useState(null);
  const [busy, setBusy]           = useState(false);

  useEffect(() => {
    if (!data) return;
    setAccepted(new Set(data.saved?.accepted || []));
    setCover(data.saved?.cover_text || data.cover_text || '');
    setUseCover(!!data.saved?.cover);
    setResult(null);
  }, [data]);

  const toggle = id => setAccepted(prev => {
    const next = new Set(prev);
    next.has(id) ? next.delete(id) : next.add(id);
    return next;
  });
  const save = async () => {
    setBusy(true); setResult(null);
    try {
      const view = await onApprove(job, [...accepted], useCover ? cover : '');
      setVersion(v => v + 1);
      setResult({ ok: true, text: view.skipped.length
        ? `Saved. ${view.skipped.length} approved change${view.skipped.length > 1 ? 's were' : ' was'} too long for the layout, so the original wording stayed.`
        : 'Saved for this job.' });
      setTab('resume');
    } catch (e) { setResult({ ok: false, text: errorText(e) }); }
    finally { setBusy(false); }
  };
  const saved = version > 0 || data?.saved;

  return (
    <div className="modal-overlay">
      <div className="modal-card modal-card-wide" role="dialog" aria-label="Tailor resume">
        <div className="modal-header">
          <div>
            <div className="modal-title">{job.title}</div>
            <div className="modal-sub">{[job.company, job.location].filter(Boolean).join(' · ')}</div>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>
        <div className="modal-body">
          {loading && <div className="modal-loading"><div className="spinner"/> Reading the job and your resume…</div>}
          {error && (
            <div className="study-empty">
              <div className="modal-error">{error}</div>
              <p>You can still select this job and apply with your original resume.</p>
              <button className="btn-small" onClick={() => onRetry(job)}>Try again</button>
            </div>
          )}
          {data && <>
            <div className="preview-match-bar">
              <strong>{data.verdict || 'Match'}{data.match_score != null && `, ${data.match_score}%`}</strong>
              <div className="preview-skills-row">
                {data.matched_skills?.slice(0, 8).map(s => <span key={s} className="preview-skill matched">✓ {s}</span>)}
                {data.missing_skills?.slice(0, 6).map(s => <span key={s} className="preview-skill missing" title="The job asks for this, and your resume doesn't mention it">{s}</span>)}
              </div>
            </div>
            <div className="modal-tabs">
              {[['changes', `Suggested changes (${data.changes.length})`], ['cover', 'Cover letter'],
                ['resume', 'Resume PDF'], ['study', 'Study plan']].map(([id, label]) => (
                <button key={id} className={`modal-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{label}</button>
              ))}
            </div>
            {tab === 'changes' && <>
              <p className="set-sub">Tick the wording you want. Anything you leave unticked stays as you wrote it.</p>
              {data.blocked > 0 && <p className="note-warn">{data.blocked} other suggestion{data.blocked > 1 ? 's were' : ' was'} removed for adding claims your resume doesn't make.</p>}
              {data.changes.length === 0 && <div className="study-empty">{data.bullets_found
                ? 'No wording changes suggested for this job.'
                : "JobLark couldn't find bullet points it can safely edit in this PDF, so your original will be used."}</div>}
              {data.changes.map(c => (
                <label key={c.id} className={`change ${accepted.has(c.id) ? 'on' : ''}`}>
                  <input type="checkbox" checked={accepted.has(c.id)} onChange={() => toggle(c.id)}/>
                  <div>
                    <div className="change-old">{c.original}</div>
                    <div className="change-new">{c.updated}</div>
                    {c.reason && <div className="track-sub">{c.reason}</div>}
                  </div>
                </label>
              ))}
            </>}
            {tab === 'cover' && <>
              <label className="check-row"><input type="checkbox" checked={useCover} onChange={e => setUseCover(e.target.checked)}/>
                <span>Use this cover letter for this job</span></label>
              {data.cover_warnings?.length > 0 && (
                <div className="note-warn">Please check:<ul>{data.cover_warnings.map(w => <li key={w}>{w}</li>)}</ul></div>
              )}
              <textarea className="cover-edit" value={cover} aria-label="Cover letter" onChange={e => setCover(e.target.value)}/>
            </>}
            {tab === 'resume' && (
              <iframe title="Resume PDF" className="inline-pdf-frame"
                src={saved ? documentPdfUrl(sessionId, job.id, 'resume', version) : resumePdfUrl(sessionId)}/>
            )}
            {tab === 'study' && <StudyPlanTab job={job} sessionId={sessionId}/>}
          </>}
        </div>
        <div className="modal-footer settings-footer">
          {result && <span role="status" className={result.ok ? 'note-ok' : 'note-bad'}>{result.text}</span>}
          <button className="modal-close-btn" onClick={onClose}>Close</button>
          {data && <button className="btn-small solid" disabled={busy} onClick={save}>
            {busy ? 'Saving…' : `Use ${accepted.size || 'no'} change${accepted.size === 1 ? '' : 's'}${useCover ? ' + cover letter' : ''}`}
          </button>}
        </div>
      </div>
    </div>
  );
}

// ── Single Job Card ───────────────────────────────────────────
function JobCard({ job, checked, documents, onToggle, onPreview, onHide }) {
  const [expanded, setExpanded] = useState(false);
  const portalColor = PORTAL_COLORS[job.portal] || PORTAL_COLORS.default;
  const company     = job.company && job.company !== 'Company not listed' ? job.company : null;
  const snippet     = job.snippet || '';
  const shortSnip   = snippet.length > 420 ? snippet.slice(0, 420) + '…' : snippet;

  return (
    <div className={`job-card-v2 ${checked ? 'selected' : ''}`}
      style={{ '--portal-color': portalColor }}>
      <div className="jc-top" onClick={() => onToggle(job.id)}>
        <div className={`jcheckbox ${checked ? 'checked' : ''}`}>{checked && '✓'}</div>
        <ScoreRing score={job.match_score} />
        <div className="jc-info">
          <div className="jc-title-row">
            <span className="jc-title">{job.title}</span>
            <span className="jc-portal-tag" style={{background: portalColor+'22', color: portalColor}}>
              {job.portal}
            </span>
          </div>
          {company && <div className="jc-company">🏢 {company}</div>}
          <div className="jc-meta-row">
            {job.location && <span className="jc-meta-chip">📍 {job.location}</span>}
            {job.salary   && <span className="jc-meta-chip salary">💰 {job.salary}</span>}
            {job.posted   && <span className="jc-meta-chip">🕐 {job.posted}</span>}
            {job.applied_on && <span className="jc-meta-chip applied">Applied {new Date(job.applied_on * 1000).toLocaleDateString()}</span>}
            {documents ? <span className="jc-meta-chip applied">Documents ready</span>
              : job.drafted && <span className="jc-meta-chip drafted">Draft to review</span>}
            <span className="jc-match-label" style={{
              color: (job.match_score||0) >= 70 ? '#00D68F'
                   : (job.match_score||0) >= 45 ? '#F7C948' : '#F0364C'
            }}>
              {(job.match_score||0) >= 70 ? '● Strong' : (job.match_score||0) >= 45 ? '● Good' : '● Weak'}
            </span>
          </div>
        </div>
        <a href={job.url} target="_blank" rel="noreferrer"
          className="jc-ext-link" onClick={e => e.stopPropagation()}>
          <ExternalLink size={14}/>
        </a>
      </div>

      {job.agent && (job.agent.why.length > 0 || job.agent.concerns.length > 0) && (
        <div className="jc-agent">
          {job.agent.why.map(w => <div key={w} className="jc-why">✓ {w}</div>)}
          {job.agent.concerns.map(c => <div key={c} className="jc-concern">• {c}</div>)}
        </div>
      )}

      {snippet && (
        <div className="jc-snippet-wrap" onClick={() => onToggle(job.id)}>
          <div className="jc-snippet">{expanded ? snippet : shortSnip}</div>
          {snippet.length > 420 && (
            <button className="jc-expand-btn"
              onClick={e => { e.stopPropagation(); setExpanded(x => !x); }}>
              {expanded ? <><ChevronUp size={12}/> Less</> : <><ChevronDown size={12}/> Read more</>}
            </button>
          )}
        </div>
      )}

      <div className="jc-actions">
        <button className="jc-preview-btn"
          onClick={e => { e.stopPropagation(); onPreview(job); }}>
          <Eye size={14}/> {job.drafted ? 'Review draft' : 'Tailor resume'}
        </button>
        {company && <button className="jc-hide" onClick={() => onHide(job.company)}>Hide {company}</button>}
        <button className={`jc-select-btn ${checked ? 'selected' : ''}`}
          onClick={e => { e.stopPropagation(); onToggle(job.id); }}>
          {checked ? <><CheckSquare size={14}/> Selected</> : <><Square size={14}/> Select to Apply</>}
        </button>
      </div>
    </div>
  );
}

// ── Main export ───────────────────────────────────────────────
export default function JobListings({
  jobs, selectedJobs, documents, sessionId, onToggle, onSelect, onPreview, preview, onClosePreview, onApprove, onHide,
}) {
  const [filter, setFilter] = useState('all');
  const [sortBy, setSortBy] = useState('match');

  const portals     = [...new Set(jobs.map(j => j.portal))];

  const filtered = jobs
    .filter(j => {
      if (filter === 'all')  return true;
      if (filter === 'high') return (j.match_score || 0) >= 70;
      return j.portal === filter;
    })
    .sort((a, b) => {
      if (sortBy === 'match')   return (b.match_score || 0) - (a.match_score || 0);
      if (sortBy === 'company') return (a.company || '').localeCompare(b.company || '');
      if (sortBy === 'portal')  return a.portal.localeCompare(b.portal);
      if (sortBy === 'title')   return a.title.localeCompare(b.title);
      return 0;
    });

  const allSelected = filtered.length > 0 && filtered.every(j => selectedJobs.has(j.id));
  const selectShown = () => {
    const next = new Set(selectedJobs);
    filtered.forEach(j => (allSelected ? next.delete(j.id) : next.add(j.id)));
    onSelect(next);
  };

  return (
    <>
      <div className="job-listings">
        <div className="listings-toolbar">
          <div className="toolbar-left">
            <button className={`filter-chip ${filter==='all'?'active':''}`} onClick={() => setFilter('all')}>
              All ({jobs.length})
            </button>
            <button className={`filter-chip ${filter==='high'?'active':''}`} onClick={() => setFilter('high')}>
              High Match ({jobs.filter(j => (j.match_score||0) >= 70).length})
            </button>
            {portals.map(p => (
              <button key={p} className={`filter-chip ${filter===p?'active':''}`} onClick={() => setFilter(p)}>
                {p} ({jobs.filter(j => j.portal === p).length})
              </button>
            ))}
          </div>
          <select className="sort-select" value={sortBy} onChange={e => setSortBy(e.target.value)}>
            <option value="match">Sort: Match Score</option>
            <option value="company">Sort: Company</option>
            <option value="portal">Sort: Portal</option>
            <option value="title">Sort: Title</option>
          </select>
        </div>

        <div className="select-all-row">
          <button className="select-all-btn" onClick={selectShown}>
            {allSelected
              ? <><CheckSquare size={15}/> Deselect shown</>
              : <><Square size={15}/> Select all shown ({filtered.length})</>
            }
          </button>
          <span className="selected-count">
            {selectedJobs.size} job{selectedJobs.size !== 1 ? 's' : ''} selected
          </span>
        </div>

        <div className="job-cards">
          {filtered.length === 0 && <div className="no-jobs">No jobs match this filter.</div>}
          {filtered.map(job => (
            <JobCard key={job.id} job={job}
              checked={selectedJobs.has(job.id)}
              onToggle={onToggle}
              onPreview={onPreview}
              onHide={onHide}
              documents={documents[job.id]}
            />
          ))}
        </div>
      </div>

      {preview && <ReviewModal preview={preview} sessionId={sessionId} onApprove={onApprove}
        onRetry={onPreview} onClose={onClosePreview}/>}
    </>
  );
}
