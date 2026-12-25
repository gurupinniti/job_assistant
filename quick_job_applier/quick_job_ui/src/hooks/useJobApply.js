import { useState, useEffect, useRef, useCallback } from 'react';
import {
  getAgent, hideCompany, startAgent, stopAgent,
  applyAction, applyJobs, errorText, getApplyStatus, getCountries, getJobTitles, getLatest,
  getResumeTitles, getSearchStatus, getSettings, previewResume, saveDocuments, searchJobs, uploadResume,
} from '../api/client';

const DEFAULT_PORTALS = ['Company sites', 'Adzuna', 'TheMuse'];

export function useJobApply() {
  const [step, setStep]                       = useState(1);
  const [jobTitles, setJobTitles]             = useState([]);
  const [countries, setCountries]             = useState({});
  const [settings, setSettings]               = useState(null);
  const [resumeFile, setResumeFile]           = useState(null);
  const [selectedTitles, setSelectedTitles]   = useState([]);
  const [selectedCountry, setSelectedCountry] = useState(null);
  const [portals, setPortals]                 = useState(DEFAULT_PORTALS);
  const [titleInfo, setTitleInfo]             = useState({ source: 'static', seniority: '' });
  const [titlesLoading, setTitlesLoading]     = useState(false);
  const [session, setSession]                 = useState(null);
  const [searching, setSearching]             = useState(false);
  const [jobs, setJobs]                       = useState([]);
  const [notes, setNotes]                     = useState([]);
  const [selectedJobs, setSelectedJobs]       = useState(new Set());
  const [preview, setPreview]                 = useState(null);   // { job, data, loading, error }
  const [apply, setApply]                     = useState({ active: null, items: {} });
  const [duplicates, setDuplicates]           = useState([]);
  const [saved, setSaved]                     = useState(null);   // last session, offered on launch
  const [loading, setLoading]                 = useState(false);
  const [error, setError]                     = useState(null);
  const [agentRun, setAgentRun]               = useState({ status: 'idle', log: [] });
  const [brief, setBrief]                     = useState(null);
  const searchTimer = useRef(null);
  const lastFile    = useRef(null);

  const refreshSettings = useCallback(() => getSettings().then(setSettings).catch(() => {}), []);

  useEffect(() => {
    getJobTitles().then(setJobTitles).catch(e => setError(errorText(e)));
    getCountries().then(setCountries).catch(() => {});
    getLatest().then(d => { if (d.session && d.jobs.length) setSaved(d); }).catch(() => {});
    getAgent().then(d => { setAgentRun(d.run); setBrief(d.brief); }).catch(() => {});
    refreshSettings();
    return () => clearInterval(searchTimer.current);
  }, [refreshSettings]);

  useEffect(() => {
    if (!resumeFile || lastFile.current === resumeFile) return;
    lastFile.current = resumeFile;
    setTitlesLoading(true); setError(null);
    getResumeTitles(resumeFile)
      .then(d => {
        if (d.titles?.length) setJobTitles(d.titles);
        setSelectedTitles((d.primary || []).slice(0, 3));
        setTitleInfo({ source: d.source, seniority: d.seniority });
      })
      .catch(e => setError(errorText(e)))
      .finally(() => setTitlesLoading(false));
  }, [resumeFile]);

  // Live status while on the Apply screen
  useEffect(() => {
    if (step !== 4) return undefined;
    const poll = () => getApplyStatus().then(setApply).catch(() => {});
    poll();
    const t = setInterval(poll, 1500);
    return () => clearInterval(t);
  }, [step]);

  // Follow the agent while it works, then load what it found
  const agentBusy = agentRun.status === 'running';
  const runSession = agentRun.session_id;
  useEffect(() => {
    if (!agentBusy) return undefined;
    const t = setInterval(() => getAgent().then(d => {
      setAgentRun(d.run);
      if (d.run.status !== 'running') {
        getLatest().then(l => {
          if (!l.session || l.session.session_id !== runSession) return;
          setSession(l.session); setJobs(l.jobs); setNotes([]); setSaved(null);
          if (l.jobs.length) setStep(cur => (cur <= 2 ? 3 : cur));
        }).catch(() => {});
      }
    }).catch(() => {}), 1200);
    return () => clearInterval(t);
  }, [agentBusy, runSession]);

  const runAgent = async () => {
    setError(null); setSelectedJobs(new Set());
    try {
      const d = await startAgent({ session_id: session.session_id, portals, brief });
      setAgentRun(d.run); setBrief(d.brief);
    } catch (e) { setError(errorText(e)); }
  };
  const hide = async company => {
    try {
      await hideCompany(company);
      setJobs(prev => prev.filter(j => j.company !== company));
      refreshSettings();
    } catch (e) { setError(errorText(e)); }
  };

  const toggle = setter => value =>
    setter(prev => (prev.includes(value) ? prev.filter(v => v !== value) : [...prev, value]));

  const analyse = async () => {
    setLoading(true); setError(null);
    try {
      const fd = new FormData();
      fd.append('resume', resumeFile);
      fd.append('job_titles', selectedTitles.join(','));
      fd.append('country', selectedCountry.value);
      fd.append('selected_portals', portals.join(','));
      setSession(await uploadResume(fd));
      setSelectedJobs(new Set()); setJobs([]); setSaved(null);
      refreshSettings();
      setStep(2);
    } catch (e) { setError(errorText(e)); } finally { setLoading(false); }
  };

  const startSearch = async () => {
    setError(null); setSearching(true); setSelectedJobs(new Set());
    const sid = session.session_id;
    const fail = e => { clearInterval(searchTimer.current); setSearching(false); setError(e); };
    try {
      await searchJobs(sid, portals, session.job_titles);
      clearInterval(searchTimer.current);
      searchTimer.current = setInterval(async () => {
        try {
          const s = await getSearchStatus(sid);
          if (s.status === 'error') fail(s.error);
          if (s.status === 'done') {
            clearInterval(searchTimer.current);
            setJobs(s.jobs); setNotes(s.notes); setSearching(false); setStep(3);
          }
        } catch (e) { fail(errorText(e)); }
      }, 1500);
    } catch (e) { fail(errorText(e)); }
  };

  const toggleJob = id => setSelectedJobs(prev => {
    const next = new Set(prev);
    next.has(id) ? next.delete(id) : next.add(id);
    return next;
  });

  const openPreview = async (job, refresh = false) => {
    setPreview({ job, loading: true });
    try {
      const d = await previewResume(session.session_id, job.id, refresh);
      setPreview(p => (p?.job.id === job.id ? { job, data: d } : p));
    } catch (e) {
      setPreview(p => (p?.job.id === job.id ? { job, error: errorText(e) } : p));
    }
  };

  const approveDocuments = async (job, accepted, coverText) => {
    const view = await saveDocuments({
      session_id: session.session_id, job_id: job.id, accepted, cover_text: coverText,
    });
    setSession(s => ({ ...s, documents: { ...s.documents,
      [job.id]: { cover: view.cover, changes: view.accepted.length } } }));
    setSelectedJobs(prev => new Set(prev).add(job.id));
    return view;
  };

  const startApplying = async (ids = [...selectedJobs], again = []) => {
    setLoading(true); setError(null);
    try {
      const r = await applyJobs(session.session_id, ids, again);
      setDuplicates(d => [...d.filter(x => !again.includes(x.id)), ...r.duplicates
        .filter(n => !d.some(x => x.id === n.id))]);
      setApply(await getApplyStatus());
    } catch (e) { setError(errorText(e)); } finally { setLoading(false); }
  };

  const act = (id, action) =>
    applyAction(id, action).then(getApplyStatus).then(setApply).catch(e => setError(errorText(e)));

  const resume = () => {
    setSession(saved.session); setJobs(saved.jobs); setNotes(saved.notes);
    setPortals(saved.session.portals.map(p => p.name)); setSaved(null); setStep(3);
  };

  const reset = () => {
    clearInterval(searchTimer.current); lastFile.current = null;
    setStep(1); setResumeFile(null); setSelectedTitles([]); setSession(null); setJobs([]);
    setNotes([]); setSelectedJobs(new Set()); setDuplicates([]); setError(null); setSearching(false);
    setTitleInfo({ source: 'static', seniority: '' });
  };

  return {
    step, setStep, goToStep: n => { if (n < step && (n > 1 || resumeFile)) setStep(n); },
    jobTitles, countries, settings, setSettings, refreshSettings,
    resumeFile, setResumeFile, selectedTitles, toggleTitle: toggle(setSelectedTitles),
    selectedCountry, setSelectedCountry, portals, togglePortal: toggle(setPortals),
    titleInfo, titlesLoading, session, searching, jobs, notes,
    selectedJobs, toggleJob, setSelectedJobs,
    preview, openPreview, closePreview: () => setPreview(null), approveDocuments,
    apply, duplicates, startApplying, act, saved, resume, dismissSaved: () => setSaved(null),
    agentRun, agentBusy, brief, setBrief, runAgent, haltAgent: () => stopAgent().catch(() => {}), hide,
    loading, error, setError, analyse, startSearch, reset,
  };
}
