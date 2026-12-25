import React, { useState } from 'react';
import CompanyList from './CompanyList';
import { errorText, getModels, saveSettings, testAi } from '../api/client';

const SERVICES = [
  ['groq', 'Groq', 'GROQ_API_KEY'], ['gemini', 'Gemini', 'GEMINI_API_KEY'],
  ['openai', 'OpenAI', 'OPENAI_API_KEY'], ['anthropic', 'Claude', 'ANTHROPIC_API_KEY'],
];
const SEARCH_KEYS = [
  ['ADZUNA_APP_ID', 'Adzuna app ID'], ['ADZUNA_APP_KEY', 'Adzuna app key'],
  ['SERPER_API_KEY', 'Serper key (Google Jobs: LinkedIn, Indeed, JobStreet and others)'],
];
const PROFILE = [
  ['first_name', 'First name'], ['last_name', 'Last name'], ['email', 'Email'], ['phone', 'Phone'],
  ['city', 'City'], ['linkedin', 'LinkedIn URL'], ['github', 'GitHub URL'], ['website', 'Website'],
];

export default function SettingsPanel({ value, onSaved, onClose }) {
  const [settings, setSettings] = useState(value.settings);
  const [profile, setProfile]   = useState(value.profile);
  const [keys, setKeys]         = useState({});
  const [keysSet, setKeysSet]   = useState(value.keys_set);
  const [models, setModels]     = useState([]);
  const [note, setNote]         = useState(null);
  const [busy, setBusy]         = useState(false);
  const provider = settings.provider;

  const save = async () => {
    const next = await saveSettings({ settings, profile, secrets: keys });
    setKeys({}); setKeysSet(next.keys_set); onSaved(next);
  };
  const run = async (fn, done) => {
    setBusy(true); setNote(null);
    try { setNote({ ok: true, text: await fn() || done }); }
    catch (e) { setNote({ ok: false, text: errorText(e) }); }
    finally { setBusy(false); }
  };
  const keyField = (name, label) => (
    <label className="field" key={name}>
      <span>{label}</span>
      <div className="field-row">
        <input type="password" autoComplete="off" value={keys[name] ?? ''}
          placeholder={keysSet[name] ? 'Saved in Keychain' : 'Not set'}
          onChange={e => setKeys({ ...keys, [name]: e.target.value })}/>
        {keysSet[name] && (
          <button type="button" className="btn-small" disabled={busy} onClick={() => run(async () => {
            const next = await saveSettings({ secrets: { [name]: '' } });
            setKeysSet(next.keys_set); onSaved(next);
          }, 'Key removed.')}>Remove</button>
        )}
      </div>
    </label>
  );

  return (
    <div className="modal-overlay">
      <div className="modal-card modal-card-wide" role="dialog" aria-label="Settings">
        <div className="modal-header">
          <div className="modal-title">Settings</div>
          <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>
        <div className="modal-body">
          <h3 className="set-title">Your details</h3>
          <p className="set-sub">Used to fill application forms. Check them before you apply.</p>
          <div className="field-grid">
            {PROFILE.map(([k, label]) => (
              <label className="field" key={k}><span>{label}</span>
                <input value={profile[k]} onChange={e => setProfile({ ...profile, [k]: e.target.value })}/>
              </label>
            ))}
          </div>

          <h3 className="set-title">AI service</h3>
          <p className="set-sub">
            Online services receive your resume text. Ollama keeps it on this Mac, and JobLark never
            switches to an online service while Ollama is chosen.
          </p>
          <label className="field"><span>Use</span>
            <select value={provider} onChange={e => { setModels([]); setSettings({ ...settings, provider: e.target.value }); }}>
              <option value="auto">Any online service I have a key for</option>
              <option value="ollama">Ollama (on this Mac)</option>
              {SERVICES.map(([id, label]) => <option key={id} value={id}>{label} only</option>)}
            </select>
          </label>
          {provider !== 'auto' && (
            <label className="field"><span>Model (leave blank to choose automatically)</span>
              <div className="field-row">
                <input list="models" value={settings.models[provider] || ''}
                  onChange={e => setSettings({ ...settings, models: { ...settings.models, [provider]: e.target.value } })}/>
                <datalist id="models">{models.map(m => <option key={m} value={m}/>)}</datalist>
                <button type="button" className="btn-small" disabled={busy} onClick={() => run(async () => {
                  await save();
                  const list = await getModels(provider);
                  setModels(list);
                  return `${list.length} models found. Click the box to choose one.`;
                })}>Find models</button>
              </div>
            </label>
          )}
          {provider !== 'ollama' && SERVICES.filter(([id]) => provider === 'auto' || provider === id)
            .map(([, label, name]) => keyField(name, `${label} key`))}

          <h3 className="set-title">Companies</h3>
          <label className="check-row">
            <input type="checkbox" checked={settings.hide_recruiters}
              onChange={e => setSettings({ ...settings, hide_recruiters: e.target.checked })}/>
            <span>Hide recruitment agencies</span>
          </label>
          <CompanyList onHiddenChange={hidden => setSettings(cur => ({ ...cur, hidden_companies: hidden }))}/>

          <h3 className="set-title">Job search keys</h3>
          <p className="set-sub">Company sites, Arbeitnow, RemoteOK and TheMuse need no key.</p>
          {SEARCH_KEYS.map(([name, label]) => keyField(name, label))}

          <h3 className="set-title">LinkedIn</h3>
          <label className="check-row">
            <input type="checkbox" checked={settings.linkedin_assist}
              onChange={e => setSettings({ ...settings, linkedin_assist: e.target.checked })}/>
            <span>Fill in LinkedIn forms for me. LinkedIn restricts automation tools and could limit your
              account. When this is off, JobLark only opens the job.</span>
          </label>
        </div>
        <div className="modal-footer settings-footer">
          {note && <span className={note.ok ? 'note-ok' : 'note-bad'} role="status">{note.text}</span>}
          <button className="modal-close-btn" disabled={busy} onClick={() => run(async () => {
            await save();
            const r = await testAi();
            return `Working${r.using ? `: ${r.using}` : ''}`;
          })}>Save and test AI</button>
          <button className="btn-small solid" disabled={busy} onClick={() => run(save, 'Saved.')}>Save</button>
        </div>
      </div>
    </div>
  );
}
