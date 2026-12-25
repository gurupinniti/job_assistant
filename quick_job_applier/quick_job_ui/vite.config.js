import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const API = ['health', 'job-titles', 'countries', 'settings', 'resume-job-titles', 'upload-resume', 'sessions',
  'resume-pdf', 'search-jobs', 'search-status', 'preview-resume', 'documents', 'document-pdf', 'study-plan',
  'apply', 'applications', 'open-documents', 'agent', 'companies'];

export default defineConfig({
  plugins: [react()],
  build: { outDir: '../quick_job_backend/webui', emptyOutDir: true },
  server: { proxy: Object.fromEntries(API.map(p => [`/${p}`, 'http://127.0.0.1:8001'])) },
});
