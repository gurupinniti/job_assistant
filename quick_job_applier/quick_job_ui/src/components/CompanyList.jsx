import React, { useEffect, useState } from 'react';
import { addCompany, errorText, getCompanies, hideCompany, removeCompany } from '../api/client';

export default function CompanyList({ onHiddenChange }) {
  const [data, setData] = useState({ companies: [], hidden: [] });
  const [link, setLink] = useState('');
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => getCompanies().then(setData).catch(e => setNote({ ok: false, text: errorText(e) }));
  useEffect(() => { load(); }, []);

  const add = async () => {
    setBusy(true); setNote(null);
    try {
      const c = await addCompany(link);
      setLink(''); setNote({ ok: true, text: `Added ${c.name}: ${c.jobs} openings.` });
      await load();
    } catch (e) { setNote({ ok: false, text: errorText(e) }); } finally { setBusy(false); }
  };
  const unhide = async name => {
    try { onHiddenChange((await hideCompany(name, false)).hidden); load(); }
    catch (e) { setNote({ ok: false, text: errorText(e) }); }
  };

  return (
    <>
      <p className="set-sub">JobLark reads these companies' own careers boards. Add any company whose jobs are on Greenhouse, Lever,
        Ashby or SmartRecruiters.</p>
      <div className="field-row add-company">
        <input value={link} aria-label="Careers board link" placeholder="Paste a job or careers board link" onChange={e => setLink(e.target.value)}/>
        <button type="button" className="btn-small" disabled={busy || !link.trim()} onClick={add}>{busy ? 'Checking…' : 'Add'}</button>
      </div>
      {note && <p className={note.ok ? 'note-ok' : 'note-bad'} role="status">{note.text}</p>}
      <div className="company-list">
        {data.companies.map(c => (
          <div key={c.id} className="company-row">
            <span>{c.name}</span>
            <span className={c.problem ? 'note-bad' : 'track-sub'}>{c.problem || (c.jobs != null ? `${c.jobs} openings` : '')}</span>
            <button type="button" className="company-x" aria-label={`Remove ${c.name}`} onClick={() => removeCompany(c.id).then(load)}>✕</button>
          </div>
        ))}
      </div>
      {data.hidden.length > 0 && (
        <p className="set-sub">Hidden: {data.hidden.map(h => (
          <button type="button" key={h} className="hidden-chip" title="Show again" onClick={() => unhide(h)}>{h} ✕</button>))}</p>
      )}
    </>
  );
}
