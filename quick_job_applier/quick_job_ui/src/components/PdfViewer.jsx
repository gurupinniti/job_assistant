import React from 'react';
import { X } from 'lucide-react';

export default function PdfViewer({ url, title = 'PDF', onClose }) {
  if (!url) return null;
  return (
    <div className="pdf-modal-overlay" onClick={onClose}>
      <div className="pdf-modal" onClick={e => e.stopPropagation()}>
        <div className="pdf-modal-header">
          <span className="pdf-modal-title">{title}</span>
          <button className="pdf-close-btn" onClick={onClose} aria-label="Close"><X size={18}/></button>
        </div>
        <iframe src={url} title={title} className="pdf-frame"/>
      </div>
    </div>
  );
}
