import { useCallback, useEffect, useRef, useState } from 'react';
import { cancelClipJob, clipUrl, getJobStatus, sourceDownloadUrl, startClipJob } from '../services/api.js';

function sourceTitle(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return 'New video clip';
  }
}

export default function useClipMaker(onClipReady) {
  const [url, setUrl] = useState('');
  const [jobId, setJobId] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [currentClip, setCurrentClip] = useState(null);
  const onClipReadyRef = useRef(onClipReady);
  const sourceUrlRef = useRef('');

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
          const clip = {
            file: next.file,
            url: clipUrl(next.file),
            sourceFile: next.source_file,
            sourceDownloadUrl: next.source_file ? sourceDownloadUrl(next.source_file) : null,
            title: sourceTitle(sourceUrlRef.current),
            originalUrl: sourceUrlRef.current,
            createdAt: new Date().toISOString(),
          };
          setCurrentClip(clip);
          onClipReadyRef.current(clip);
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
    if (!sourceUrl || jobId) return;
    setError('');
    setCurrentClip(null);
    setStatus(null);
    setCancelling(false);
    sourceUrlRef.current = sourceUrl;

    try {
      const result = await startClipJob(sourceUrl);
      setStatus({ state: result.state, stage: result.stage, progress: result.progress, message: 'Queued.' });
      setJobId(result.id);
    } catch (startError) {
      setError(startError.message || 'Could not start the clip job.');
    }
  }, [jobId, url]);

  const cancelJob = useCallback(async () => {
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
  }, [cancelling, jobId]);

  const selectClip = useCallback((clip) => {
    setCurrentClip(clip);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  return {
    url,
    setUrl,
    jobId,
    status,
    error,
    cancelling,
    currentClip,
    isRunning: Boolean(jobId),
    makeClip,
    cancelJob,
    selectClip,
    dismissClip: () => setCurrentClip(null),
  };
}
