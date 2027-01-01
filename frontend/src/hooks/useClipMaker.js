import { useCallback, useEffect, useRef, useState } from 'react';
import {
  cancelClipJob,
  clipUrl,
  getJobStatus,
  sourceDownloadUrl,
  startClipJob,
  startDownloadJob,
  uploadClipJob,
  uploadDownloadJob,
  videoUrl,
} from '../services/api.js';

function sourceTitle(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url.replace(/^.*[\\/]/, '').replace(/\.[^.]+$/, '') || 'Uploaded video';
  }
}

export default function useClipMaker(onClipReady) {
  const [url, setUrl] = useState('');
  const [lengthChoice, setLengthChoice] = useState('30');
  const [customSeconds, setCustomSeconds] = useState(30);
  const [aspect, setAspect] = useState('vertical');
  const [framing, setFraming] = useState('fit');
  const [jobId, setJobId] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [currentClip, setCurrentClip] = useState(null);
  const [currentDownload, setCurrentDownload] = useState(null);
  const onClipReadyRef = useRef(onClipReady);
  const sourceUrlRef = useRef('');
  const uploadRequestRef = useRef(null);
  const uploadCancelledRef = useRef(false);

  useEffect(() => {
    onClipReadyRef.current = onClipReady;
  }, [onClipReady]);

  useEffect(() => {
    if (!jobId) return undefined;
    let stopped = false;

    async function pollStatus() {
      try {
        const next = await getJobStatus(jobId);
        if (stopped) return;
        setStatus(next);

        if (next.state === 'done' && next.file) {
          if (next.kind === 'download') {
            const download = {
              kind: 'full_video',
              file: next.file,
              url: videoUrl(next.file),
              title: sourceTitle(sourceUrlRef.current),
              originalUrl: sourceUrlRef.current,
              fileSize: next.file_size,
              createdAt: new Date().toISOString(),
            };
            setCurrentDownload(download);
            setCurrentClip(null);
            onClipReadyRef.current(download);
          } else {
            const clip = {
              kind: 'clip',
              file: next.file,
              url: clipUrl(next.file),
              sourceFile: next.source_file,
              sourceDownloadUrl: next.source_file ? sourceDownloadUrl(next.source_file) : null,
              title: sourceTitle(sourceUrlRef.current),
              originalUrl: sourceUrlRef.current,
              createdAt: new Date().toISOString(),
            };
            setCurrentClip(clip);
            setCurrentDownload(null);
            onClipReadyRef.current(clip);
          }
          setJobId(null);
          setCancelling(false);
        } else if (['error', 'cancelled'].includes(next.state)) {
          setError(next.state === 'error' ? next.message || 'The clip could not be created.' : 'Clip creation was cancelled.');
          setJobId(null);
          setCancelling(false);
        }
      } catch (pollError) {
        if (!stopped) {
          setError(pollError.message || 'Could not get job status.');
          setJobId(null);
          setCancelling(false);
        }
      }
    }

    pollStatus();
    const timer = window.setInterval(pollStatus, 1500);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [jobId]);

  const makeClip = useCallback(async () => {
    const sourceUrl = url.trim();
    const clipSettings = {
      clip_seconds: lengthChoice === 'custom' ? Number(customSeconds) : Number(lengthChoice),
      aspect,
      framing,
    };
    if ((!selectedFile && !sourceUrl) || jobId || uploading) return;
    setError('');
    setCurrentClip(null);
    setCurrentDownload(null);
    setStatus(null);
    setCancelling(false);
    setUploadProgress(0);
    uploadCancelledRef.current = false;
    sourceUrlRef.current = selectedFile ? selectedFile.name : sourceUrl;

    try {
      let result;
      if (selectedFile) {
        setUploading(true);
        result = await uploadClipJob(
          selectedFile,
          clipSettings,
          setUploadProgress,
          (request) => { uploadRequestRef.current = request; },
        );
        uploadRequestRef.current = null;
        setUploading(false);
      } else {
        result = await startClipJob(sourceUrl, clipSettings);
      }
      setStatus({ state: result.state, stage: result.stage, progress: result.progress, message: 'Queued.' });
      setJobId(result.id);
    } catch (startError) {
      uploadRequestRef.current = null;
      setUploading(false);
      if (!uploadCancelledRef.current) setError(startError.message || 'Could not start the clip job.');
    }
  }, [aspect, customSeconds, framing, jobId, lengthChoice, selectedFile, uploading, url]);

  const startFullDownload = useCallback(async () => {
    const sourceUrl = url.trim();
    if ((!selectedFile && !sourceUrl) || jobId || uploading) return;
    setError('');
    setCurrentDownload(null);
    setCurrentClip(null);
    setStatus(null);
    setCancelling(false);
    setUploadProgress(0);
    uploadCancelledRef.current = false;
    sourceUrlRef.current = selectedFile ? selectedFile.name : sourceUrl;

    try {
      let result;
      if (selectedFile) {
        setStatus({ kind: 'download', stage: 'uploading', progress: 0, message: 'Uploading video…' });
        setUploading(true);
        result = await uploadDownloadJob(
          selectedFile,
          setUploadProgress,
          (request) => { uploadRequestRef.current = request; },
        );
        uploadRequestRef.current = null;
        setUploading(false);
      } else {
        result = await startDownloadJob(sourceUrl);
      }
      setStatus({ ...result, kind: 'download', message: 'Queued.' });
      setJobId(result.id);
    } catch (startError) {
      uploadRequestRef.current = null;
      setUploading(false);
      if (!uploadCancelledRef.current) setError(startError.message || 'Could not start the download job.');
    }
  }, [jobId, selectedFile, uploading, url]);

  const cancelJob = useCallback(async () => {
    if (uploading && !cancelling) {
      uploadCancelledRef.current = true;
      setCancelling(true);
      uploadRequestRef.current?.abort();
      setUploading(false);
      setCancelling(false);
      setError('Upload cancelled.');
      return;
    }
    if (!jobId || cancelling) return;
    setCancelling(true);
    setError('');
    try {
      await cancelClipJob(jobId);
      setStatus((previous) => previous ? { ...previous, state: 'cancelling', message: 'Cancellation requested…' } : previous);
    } catch (cancelError) {
      setError(cancelError.message || 'Could not cancel this job.');
      setCancelling(false);
    }
  }, [cancelling, jobId, uploading]);

  const selectClip = useCallback((clip) => {
    if (clip.kind === 'full_video') {
      setCurrentDownload(clip);
      setCurrentClip(null);
    } else {
      setCurrentClip(clip);
      setCurrentDownload(null);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  return {
    url,
    setUrl,
    lengthChoice,
    setLengthChoice,
    customSeconds,
    setCustomSeconds,
    aspect,
    setAspect,
    framing,
    setFraming,
    clipSettings: {
      clip_seconds: lengthChoice === 'custom' ? Number(customSeconds) : Number(lengthChoice),
      aspect,
      framing,
    },
    selectedFile,
    setSelectedFile,
    uploading,
    uploadProgress,
    jobId,
    status,
    error,
    cancelling,
    currentClip,
    currentDownload,
    isRunning: Boolean(jobId) || uploading,
    makeClip,
    startFullDownload,
    cancelJob,
    selectClip,
    dismissClip: () => {
      setCurrentClip(null);
      setCurrentDownload(null);
    },
  };
}
