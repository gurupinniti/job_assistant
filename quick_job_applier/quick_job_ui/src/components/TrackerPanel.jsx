import React, { useCallback, useEffect, useState } from 'react';
import { ExternalLink, FolderOpen, Trash2 } from 'lucide-react';
import {
  applicationPdfUrl, deleteApplication, editApplication, errorText, getApplications, openDocuments,
} from '../api/client';
import PdfViewer from './PdfViewer';

const CHOICES = [
  ['submitted', 'Submitted'], ['interview', 'Interview'], ['offer', 'Offer'], ['rejected', 'Rejected'],
  ['not_confirmed', 'Not confirmed'], ['skipped', 'Skipped'],
];
const date = t => (t ? new Date(t * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');

export default function TrackerPanel({ onClose }) {
  const [rows, setRows]         = useState(null);
  const [error, setError]       = useState(null);
  const [viewer, setViewer]     = useState(null);
  const [removing, setRemoving] = useState(null);

  const load = useCallback(() => getApplications().then(setRows).catch(e => setError(errorText(e))), []);
  useEffect(() => { load(); }, [load]);
  const run = p => p.then(() => { setError(null); return load(); }).catch(e => setError(errorText(e)));
  const sent = (rows || []).filter(r => r.submitted).length;

  return (
    <>
      <div className="modal-overlay">
        <div className="modal-card modal-card-wide" role="dialog" aria-label="My applications">
          <div className="modal-header">
            <div>
              <div className="modal-title">My applications</div>
              <div className="modal-sub">{sent} submitted</div>
            </div>
            <div className="field-row">
              <button className="btn-small" onClick={() => run(openDocuments())}><FolderOpen size={14}/> Documents</button>
              <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
            </div>
          </div>
          <div className="modal-body">
            {error && <div className="error-banner">{error}</div>}
            {rows?.length === 0 && <div className="applied-empty">Jobs you apply to will appear here.</div>}
            {(rows || []).map(r => (
              <div key={r.id} className="track-row">
                <div className="track-main">
                  <div className="track-title">{r.title} <a href={r.url} target="_blank" rel="noreferrer" aria-label="Open job"><ExternalLink size={13}/></a></div>
                  <div className="track-sub">
                    {[r.company, r.portal, r.submitted ? `Submitted ${date(r.submitted)}` : `Opened ${date(r.created)}`].filter(Boolean).join(' · ')}
                  </div>
                  <div className="track-sub">{r.message}</div>
                  <input className="track-notes" defaultValue={r.notes} placeholder="Notes"
                    onBlur={e => e.target.value !== r.notes && run(editApplication(r.id, { notes: e.target.value }))}/>
                </div>
                <div className="track-side">
                  <select value={CHOICES.some(([v]) => v === r.status) ? r.status : ''} disabled={r.active}
                    aria-label={`Status of ${r.title}`}
                    onChange={e => run(editApplication(r.id, { status: e.target.value }))}>
                    {!CHOICES.some(([v]) => v === r.status) && <option value="">{r.active ? 'In progress' : 'Not finished'}</option>}
                    {CHOICES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                  <div className="field-row">
                    {r.has_resume && <button className="btn-small" onClick={() => setViewer({ url: applicationPdfUrl(r.id, 'resume'), title: 'Resume used' })}>Resume</button>}
                    {r.has_cover && <button className="btn-small" onClick={() => setViewer({ url: applicationPdfUrl(r.id, 'cover'), title: 'Cover letter used' })}>Cover</button>}
                    {removing === r.id
                      ? <button className="btn-small danger" onClick={() => run(deleteApplication(r.id))}>Remove?</button>
                      : <button className="btn-small" aria-label={`Remove ${r.title}`} onClick={() => setRemoving(r.id)}><Trash2 size={13}/></button>}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      {viewer && <PdfViewer {...viewer} onClose={() => setViewer(null)}/>}
    </>
  );
}
