import axios from 'axios';

const api  = axios.create({ baseURL: '/' });
const data = r => r.data;

export const errorText = e => {
  const detail = e.response?.data?.detail;
  return typeof detail === 'string' ? detail : e.message;
};

export const getJobTitles    = () => api.get('/job-titles').then(r => r.data.job_titles);
export const getCountries    = () => api.get('/countries').then(data);
export const getLatest       = () => api.get('/sessions/latest').then(data);
export const getResumeTitles = file => {
  const fd = new FormData();
  fd.append('resume', file);
  return api.post('/resume-job-titles', fd).then(data);
};
export const uploadResume    = fd => api.post('/upload-resume', fd).then(data);
export const searchJobs      = (session_id, confirmed_portals, confirmed_job_titles) =>
  api.post('/search-jobs', { session_id, confirmed_portals, confirmed_job_titles }).then(data);
export const getSearchStatus = id => api.get(`/search-status/${id}`).then(data);

export const previewResume   = (session_id, job_id, refresh = false) =>
  api.post('/preview-resume', { session_id, job_id, refresh }).then(data);
export const saveDocuments   = body => api.post('/documents', body).then(data);
export const getStudyPlan    = (session_id, job_id) =>
  api.post('/study-plan', { session_id, job_id }).then(r => r.data.study_plan);

export const applyJobs       = (session_id, job_ids, apply_again = []) =>
  api.post('/apply', { session_id, job_ids, apply_again }).then(data);
export const getApplyStatus  = () => api.get('/apply-status').then(data);
export const applyAction     = (id, action) => api.post('/apply-action', { id, action }).then(data);

export const getSettings     = () => api.get('/settings').then(data);
export const saveSettings    = body => api.put('/settings', body).then(data);
export const testAi          = () => api.post('/settings/test-ai').then(data);
export const getModels       = provider => api.get(`/settings/models/${provider}`).then(r => r.data.models);

export const getApplications   = () => api.get('/applications').then(r => r.data.applications);
export const editApplication   = (id, body) => api.patch(`/applications/${id}`, body).then(data);
export const deleteApplication = id => api.delete(`/applications/${id}`).then(data);
export const openDocuments     = () => api.post('/open-documents').then(data);

export const resumePdfUrl      = sid => `/resume-pdf/${sid}`;
export const documentPdfUrl    = (sid, jobId, doc, v) => `/document-pdf/${sid}/${jobId}?doc=${doc}&v=${v}`;
export const applicationPdfUrl = (id, doc) => `/applications/${id}/pdf?doc=${doc}`;

export const getAgent      = () => api.get('/agent').then(data);
export const startAgent    = body => api.post('/agent/start', body).then(data);
export const stopAgent     = () => api.post('/agent/stop').then(data);
export const getCompanies  = () => api.get('/companies').then(data);
export const addCompany    = link => api.post('/companies', { link }).then(data);
export const removeCompany = id => api.delete(`/companies/${encodeURIComponent(id)}`).then(data);
export const hideCompany   = (company, hidden = true) => api.post('/companies/hide', { company, hidden }).then(data);
