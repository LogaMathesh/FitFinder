import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import './Upload.css';
import { apiFetch } from '../lib/api';
import { notifyAwards } from '../lib/progress';
import { CheckCircle2, ImagePlus, Loader2, UploadCloud, XCircle } from 'lucide-react';
import { Helmet } from "react-helmet-async";

const CLOUD_NAME = import.meta.env.VITE_CLOUDINARY_CLOUD_NAME;
const UPLOAD_PRESET = import.meta.env.VITE_CLOUDINARY_UPLOAD_PRESET;
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const PARALLEL_UPLOADS = 3;

function makeUpload(file) {
  const tooBig = file.size > MAX_FILE_BYTES;
  const notImage = !file.type.startsWith('image/');
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    file,
    previewUrl: URL.createObjectURL(file),
    status: tooBig || notImage ? 'error' : 'idle',
    retryable: !(tooBig || notImage),
    result: null,
    message: notImage ? 'This file is not an image.' : tooBig ? 'Images must be 10 MB or smaller.' : '',
  };
}

export default function Upload() {
  const [uploads, setUploads] = useState([]);
  const [globalMessage, setGlobalMessage] = useState('');
  const [dragging, setDragging] = useState(false);
  const uploadsRef = useRef(uploads);
  uploadsRef.current = uploads;
  const configured = Boolean(CLOUD_NAME && UPLOAD_PRESET);

  // Free the preview images when the page is left.
  useEffect(() => () => {
    uploadsRef.current.forEach((item) => URL.revokeObjectURL(item.previewUrl));
  }, []);

  const addFiles = (fileList) => {
    const selectedFiles = Array.from(fileList || []);
    if (selectedFiles.length === 0) return;
    setUploads((prev) => {
      // Keep finished items, replace anything not yet sent.
      prev.filter((item) => item.status !== 'completed').forEach((item) => URL.revokeObjectURL(item.previewUrl));
      return [...prev.filter((item) => item.status === 'completed'), ...selectedFiles.map(makeUpload)];
    });
    setGlobalMessage('');
  };

  const handleFileChange = (e) => {
    addFiles(e.target.files);
    e.target.value = ''; // so choosing the same file again still triggers onChange
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    if (!isAnyLoading) addFiles(e.dataTransfer.files);
  };

  const updateUploadState = (id, updates) => {
    setUploads((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...updates } : item))
    );
  };

  const processOne = async (uploadItem) => {
    updateUploadState(uploadItem.id, { status: 'uploading', message: 'Uploading…' });

    const cloudinaryFormData = new FormData();
    cloudinaryFormData.append('file', uploadItem.file);
    cloudinaryFormData.append('upload_preset', UPLOAD_PRESET);

    try {
      const cloudRes = await fetch(
        `https://api.cloudinary.com/v1_1/${CLOUD_NAME}/image/upload`,
        { method: 'POST', body: cloudinaryFormData }
      );
      if (!cloudRes.ok) throw new Error('cloudinary');
      const cloudData = await cloudRes.json();

      updateUploadState(uploadItem.id, { status: 'processing', message: 'AI is reading this piece…' });

      const backendRes = await apiFetch('/classify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image_url: cloudData.secure_url }),
      });
      const data = await backendRes.json().catch(() => ({}));

      if (backendRes.ok) {
        updateUploadState(uploadItem.id, {
          status: 'completed',
          result: data,
          message: data.message || 'Saved to your wardrobe.',
        });
        notifyAwards(data.awards);
      } else {
        updateUploadState(uploadItem.id, {
          status: 'error',
          message: data.message || data.error || 'We could not analyze this image.',
        });
      }
    } catch {
      updateUploadState(uploadItem.id, { status: 'error', message: 'Upload failed. Check your connection and retry.' });
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!configured) return;
    const pending = uploads.filter((u) => u.status === 'idle' || (u.status === 'error' && u.retryable));
    if (pending.length === 0) {
      setGlobalMessage('Choose at least one image first.');
      return;
    }
    // A few at a time, so a big batch doesn't flood the network.
    const queue = [...pending];
    const worker = async () => {
      while (queue.length) {
        await processOne(queue.shift());
      }
    };
    await Promise.all(Array.from({ length: Math.min(PARALLEL_UPLOADS, queue.length) }, worker));
  };

  const isAnyLoading = uploads.some((u) => u.status === 'uploading' || u.status === 'processing');
  const selectedCount = uploads.length;
  const completedCount = uploads.filter((u) => u.status === 'completed').length;
  const readyCount = uploads.filter((u) => u.status === 'idle' || (u.status === 'error' && u.retryable)).length;

  return (
    <div className="upload-container">
      <Helmet>
  <title>Upload & Classify Dresses with AI | FitFinder</title>
  <meta
    name="description"
    content="Upload dress images and let AI identify clothing styles, colors, and outfit categories automatically."
  />
  <meta
    name="keywords"
    content="dress classifier, clothing classification, fashion image recognition, AI clothing detector"
  />
</Helmet>
      <div className="upload-header">
        <span className="upload-kicker">Wardrobe intake</span>
        <h2>Upload Your Outfits</h2>
        <p>Choose one or more outfit photos. Each image is analyzed and saved for history, suggestions, and chatbot search.</p>
      </div>

      {!configured && (
        <p className="message error" role="alert">
          Uploads aren't set up yet: VITE_CLOUDINARY_CLOUD_NAME and VITE_CLOUDINARY_UPLOAD_PRESET are missing.
        </p>
      )}

      <form onSubmit={handleUpload} className="upload-form">
        <label
          className={`file-dropzone ${isAnyLoading || !configured ? 'disabled' : ''} ${dragging ? 'dragging' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <ImagePlus size={30} aria-hidden="true" />
          <span>{selectedCount ? `${selectedCount} image${selectedCount > 1 ? 's' : ''} selected` : 'Drop photos here or click to choose'}</span>
          <small>JPG, PNG or WEBP, up to 10 MB each</small>
          <input
            type="file"
            accept="image/*"
            multiple
            onChange={handleFileChange}
            disabled={isAnyLoading || !configured}
          />
        </label>

        <div className="upload-actions">
          <button type="submit" disabled={isAnyLoading || readyCount === 0 || !configured}>
            {isAnyLoading ? <Loader2 size={18} className="spin-icon" /> : <UploadCloud size={18} />}
            <span>
              {isAnyLoading
                ? 'Analyzing…'
                : readyCount === 0
                  ? 'Analyze outfits'
                  : `Analyze ${readyCount} outfit${readyCount > 1 ? 's' : ''}`}
            </span>
          </button>
          {selectedCount > 0 && (
            <span className="upload-summary" aria-live="polite">{completedCount}/{selectedCount} saved</span>
          )}
          {completedCount > 0 && !isAnyLoading && (
            <Link to="/history" className="upload-view-link">View in wardrobe</Link>
          )}
        </div>
      </form>

      {globalMessage && <p className="message error" role="alert">{globalMessage}</p>}

      <div className="upload-preview-grid">
        {uploads.map((upload) => (
          <article key={upload.id} className={`upload-preview-card ${upload.status}`}>
            <div className="upload-preview-image">
              <img src={upload.previewUrl} alt="Selected outfit preview" />
              <span className="upload-status-badge">
                {upload.status === 'completed' && <CheckCircle2 size={15} />}
                {upload.status === 'error' && <XCircle size={15} />}
                {(upload.status === 'uploading' || upload.status === 'processing') && <Loader2 size={15} className="spin-icon" />}
                {upload.status}
              </span>
            </div>

            {upload.message && <p className="upload-card-message">{upload.message}</p>}

            {upload.status === 'completed' && upload.result && (
              <div className="upload-result-tags">
                <span>{upload.result.position}</span>
                <span>{upload.result.style}</span>
                <span>{upload.result.color}</span>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
