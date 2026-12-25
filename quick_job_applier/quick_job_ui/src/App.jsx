import React, { useEffect, useMemo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { AlertCircle, Bird, ChevronRight, Eye, ListChecks, Settings } from 'lucide-react';

import { useJobApply }       from './hooks/useJobApply';
import StepIndicator         from './components/StepIndicator';
import ResumeDropzone        from './components/ResumeDropzone';
import JobTitleSelector      from './components/JobTitleSelector';
import CountrySearch         from './components/CountrySearch';
import JobListings           from './components/JobListings';
import PdfViewer             from './components/PdfViewer';
import ApplyStep             from './components/ApplyStep';
import SettingsPanel         from './components/SettingsPanel';
import AgentStep             from './components/AgentStep';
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
    agentRun, agentBusy, brief, setBrief, runAgent, haltAgent, hide,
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
            <div className="logo"><Bird size={24} strokeWidth={2.5}/><span>Job<span className="logo-dot">Lark</span></span></div>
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
        {agentBusy && step !== 2 && (
          <div className="banner"><span><span className="spinner-sm"/> The agent is working: {agentRun.log.at(-1)?.text}</span>
            <button className="btn-small" onClick={haltAgent}>Stop</button></div>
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

              <button
                className={`btn-primary ${loading ? 'loading' : ''}`}
                disabled={!canAnalyse || loading}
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
          {step === 2 && session && brief && (
            <motion.div key="step2" {...slide} className="step-content">
              <AgentStep session={session} portals={portals} onTogglePortal={togglePortal} brief={brief} onBrief={setBrief}
                run={agentRun} busy={agentBusy} searching={searching} aiReady={settings?.ai_ready}
                onRun={runAgent} onStop={haltAgent} onQuickSearch={startSearch}/>
            </motion.div>
          )}

          {step === 3 && (
            <motion.div key="step3" {...slide} className="step-content">
              <section className="card">
                <h2 className="card-title"><span className="card-num">03</span> Choose jobs
                  <span className="card-count">{jobs.length} found</span></h2>
                <p className="card-sub">Select the jobs you like. Review the drafts the agent made, tailor your resume yourself, or use your original.</p>
                {notes.length > 0 && <div className="note-warn"><ul>{notes.map(n => <li key={n}>{n}</li>)}</ul></div>}
                {jobs.length === 0
                  ? <div className="empty-state">No jobs found. Try other titles, add companies in Settings, or relax your instructions.</div>
                  : <JobListings jobs={jobs} selectedJobs={selectedJobs} documents={session.documents}
                      sessionId={session.session_id} onToggle={toggleJob} onSelect={setSelectedJobs}
                      preview={preview} onPreview={openPreview} onClosePreview={closePreview} onApprove={approveDocuments} onHide={hide}/>}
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
