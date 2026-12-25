import React, { useEffect, useMemo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { AlertCircle, Briefcase, ChevronRight, Eye, ListChecks, Search, Settings } from 'lucide-react';

import { useJobApply }       from './hooks/useJobApply';
import StepIndicator         from './components/StepIndicator';
import ResumeDropzone        from './components/ResumeDropzone';
import JobTitleSelector      from './components/JobTitleSelector';
import CountrySearch         from './components/CountrySearch';
import { PortalConfirmCard } from './components/PortalCard';
import PortalMultiSelect     from './components/PortalMultiSelect';
import JobListings           from './components/JobListings';
import PdfViewer             from './components/PdfViewer';
import ApplyStep             from './components/ApplyStep';
import SettingsPanel         from './components/SettingsPanel';
import TrackerPanel          from './components/TrackerPanel';
import './App.css';

const slide = {
  initial: { opacity: 0, x: 24 },
  animate: { opacity: 1, x: 0, transition: { duration: 0.25, ease: 'easeOut' } },
  exit:    { opacity: 0, x: -24, transition: { duration: 0.15 } },
};

export default function App() {
  const {
    step, setStep, goToStep, jobTitles, countries, settings, setSettings,
    resumeFile, setResumeFile, selectedTitles, toggleTitle, selectedCountry, setSelectedCountry,
    portals, togglePortal, titleInfo, titlesLoading, session, searching, jobs, notes,
    selectedJobs, toggleJob, setSelectedJobs, preview, openPreview, closePreview, approveDocuments,
    apply, duplicates, startApplying, act, saved, resume, dismissSaved,
    loading, error, analyse, startSearch, reset,
  } = useJobApply();

  const [showPdfPreview, setShowPdfPreview] = useState(false);
  const [panel, setPanel] = useState(null);
  const fileUrl = useMemo(() => (resumeFile ? URL.createObjectURL(resumeFile) : null), [resumeFile]);
  useEffect(() => () => { if (fileUrl) URL.revokeObjectURL(fileUrl); }, [fileUrl]);

  const canAnalyse = resumeFile && selectedTitles.length > 0 && selectedCountry;

  return (
    <div className="app">
      <div className="bg-mesh" />
      <div className="layout">
        <header className="header">
          <div className="header-row">
            <div className="logo"><Briefcase size={22} strokeWidth={2.5}/><span>QuickJob <span className="logo-dot">Applier</span></span></div>
            <div className="field-row">
              <button className="header-action-btn" onClick={() => setPanel('tracker')}><ListChecks size={16}/> My applications</button>
              <button className="header-action-btn" disabled={!settings} onClick={() => setPanel('settings')}><Settings size={16}/> Settings</button>
            </div>
          </div>
        </header>

        {settings && !settings.ai_ready && (
          <div className="banner">
            <span>Add an AI key or choose Ollama to read your resume properly and tailor it.</span>
            <button className="btn-small solid" onClick={() => setPanel('settings')}>Open settings</button>
          </div>
        )}
        {step === 1 && saved && (
          <div className="banner">
            <span>You have a saved search with {saved.jobs.length} jobs for {saved.session.job_titles[0]}.</span>
            <div className="field-row">
              <button className="btn-small solid" onClick={resume}>Continue it</button>
              <button className="btn-small" onClick={dismissSaved}>Dismiss</button>
            </div>
          </div>
        )}

        <StepIndicator current={step} onGoToStep={goToStep}/>
        {error && <div className="error-banner" role="alert"><AlertCircle size={16}/> {error}</div>}

        <AnimatePresence mode="wait">

          {/* ── STEP 1 ── */}
          {step === 1 && (
            <motion.div key="step1" {...slide} className="step-content">
              <section className="card">
                <h2 className="card-title"><span className="card-num">01</span> Upload Resume</h2>
                <ResumeDropzone file={resumeFile} onFile={setResumeFile}/>
                {resumeFile && (
                  <button
                    className="preview-pdf-btn"
                    onClick={() => setShowPdfPreview(true)}
                  >
                    <Eye size={14}/> Preview uploaded PDF
                  </button>
                )}
              </section>

              <section className="card">
                <h2 className="card-title">
                  <span className="card-num">02</span> Job Titles
                  {titlesLoading && <span className="titles-loading"><span className="spinner-sm"/> Analysing resume...</span>}
                  {!titlesLoading && titleInfo.source !== 'static' && (
                    <span className={`title-source-badge ${titleInfo.source}`}>
                      {titleInfo.source === 'taxonomy' ? '📋 From skills' : '🤖 AI suggested'}
                      {titleInfo.seniority && ` · ${titleInfo.seniority}`}
                    </span>
                  )}
                  {selectedTitles.length > 0 &&
                    <span className="card-count">{selectedTitles.length} selected</span>}
                </h2>
                {!titlesLoading && titleInfo.source !== 'static' && (
                  <p className="card-sub">
                    Suggested based on your resume. Select all that apply — you can add more below.
                  </p>
                )}
                <JobTitleSelector titles={jobTitles} selected={selectedTitles} onToggle={toggleTitle} primaryTitles={jobTitles.slice(0, 4)}/>
              </section>

              <section className="card">
                <h2 className="card-title"><span className="card-num">03</span> Target Country</h2>
                <CountrySearch countries={countries} selected={selectedCountry} onSelect={setSelectedCountry}/>
              </section>

              <section className="card">
                <h2 className="card-title">
                  <span className="card-num">04</span> Select Portals
                  <span className="card-count">{portals.length} selected</span>
                </h2>
                <PortalMultiSelect selected={portals} onToggle={togglePortal}/>
              </section>

              <button
                className={`btn-primary ${loading ? 'loading' : ''}`}
                disabled={!canAnalyse || loading || portals.length === 0}
                onClick={analyse}
              >
                {loading
                  ? <><span className="spinner"/> Reading your resume…</>
                  : <>Continue <ChevronRight size={18}/></>
                }
              </button>
            </motion.div>
          )}

          {/* ── STEP 2 ── */}
          {step === 2 && session && (
            <motion.div key="step2" {...slide} className="step-content">

              <section className="card candidate-card">
                <h2 className="card-title"><span className="card-num">👤</span> {session.candidate}</h2>
                <div className="stat-row">
                  <div className="stat"><div className="stat-val">{session.experience ?? '—'}</div><div className="stat-lbl">Years Exp</div></div>
                  <div className="stat"><div className="stat-val">{session.skills_found?.length ?? 0}</div><div className="stat-lbl">Skills</div></div>
                  <div className="stat"><div className="stat-val">{session.portals?.length ?? 0}</div><div className="stat-lbl">Portals</div></div>
                  <div className="stat"><div className="stat-val">{portals.length}</div><div className="stat-lbl">Selected</div></div>
                </div>
                {session.parse_warning && <p className="note-warn">The AI could not read your resume, so only basic details were found. {session.parse_warning}</p>}
                <div className="skill-tags">
                  {(session.skills_found || []).map(s => <span key={s} className="skill-tag">{s}</span>)}
                </div>
              </section>

              <section className="card">
                <h2 className="card-title">
                  <span className="card-num">🌐</span> Confirm Portals
                  <span className="card-count">{portals.length} selected</span>
                </h2>
                <p className="card-sub">Portals are ordered by ease of apply — Tier 1 requires no login.</p>
                <div className="portal-tier-legend">
                  <span className="tier-badge t1">Tier 1 — No login</span>
                  <span className="tier-badge t2">Tier 2 — Optional login</span>
                  <span className="tier-badge t3">Tier 3 — Login required</span>
                </div>
                <div className="portal-list">
                  {(session.portals || [])
                    .map(p => (
                      <PortalConfirmCard
                        key={p.name}
                        portal={p}
                        checked={portals.includes(p.name)}
                        onToggle={togglePortal}
                      />
                    ))
                  }
                  <p className="portal-step2-hint">
                    These are the portals you selected in Step 1.
                    Uncheck any you want to skip for this search.
                  </p>
                </div>
              </section>

              <button
                className={`btn-primary ${loading || searching ? 'loading' : ''}`}
                disabled={!portals.length || loading || searching}
                onClick={startSearch}
              >
                {searching
                  ? <><span className="spinner"/> Searching Jobs...</>
                  : <><Search size={18}/> Search Jobs on {portals.length} Portal{portals.length !== 1 ? 's' : ''}</>
                }
              </button>
              {searching && (
                <div className="search-progress">
                  <div className="spinner-sm"/>
                  <span>This can take up to a minute.</span>
                </div>
              )}
            </motion.div>
          )}

          {step === 3 && (
            <motion.div key="step3" {...slide} className="step-content">
              <section className="card">
                <h2 className="card-title"><span className="card-num">03</span> Choose jobs
                  <span className="card-count">{jobs.length} found</span></h2>
                <p className="card-sub">Select the jobs you like. You can tailor your resume for each one, or use your original.</p>
                {notes.length > 0 && <div className="note-warn"><ul>{notes.map(n => <li key={n}>{n}</li>)}</ul></div>}
                {jobs.length === 0
                  ? <div className="empty-state">No jobs found. Try other titles or portals.</div>
                  : <JobListings jobs={jobs} selectedJobs={selectedJobs} documents={session.documents}
                      sessionId={session.session_id} onToggle={toggleJob} onSelect={setSelectedJobs}
                      preview={preview} onPreview={openPreview} onClosePreview={closePreview} onApprove={approveDocuments}/>}
              </section>
              <button className="btn-primary sticky" disabled={!selectedJobs.size} onClick={() => setStep(4)}>
                Continue with {selectedJobs.size} job{selectedJobs.size !== 1 ? 's' : ''} <ChevronRight size={18}/>
              </button>
            </motion.div>
          )}

          {step === 4 && (
            <motion.div key="step4" {...slide} className="step-content">
              <ApplyStep ids={selectedJobs} jobs={jobs} documents={session.documents} apply={apply}
                duplicates={duplicates} profile={settings?.profile} loading={loading}
                onStart={startApplying} onAct={act} onEditDetails={() => setPanel('settings')} onReset={reset}/>
            </motion.div>
          )}

        </AnimatePresence>
      </div>

      {showPdfPreview && fileUrl && <PdfViewer url={fileUrl} title={resumeFile.name} onClose={() => setShowPdfPreview(false)}/>}
      {panel === 'settings' && settings && <SettingsPanel value={settings} onSaved={setSettings} onClose={() => setPanel(null)}/>}
      {panel === 'tracker' && <TrackerPanel onClose={() => setPanel(null)}/>}
    </div>
  );
}
