import { useCallback, useEffect, useState } from 'react';

const HISTORY_KEY = 'clip-studio-history-v1';

function readHistory() {
  try {
    const stored = JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]');
    return Array.isArray(stored) ? stored : [];
  } catch {
    return [];
  }
}

export default function useSessionHistory() {
  const [clips, setClips] = useState(readHistory);

  useEffect(() => {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(clips));
  }, [clips]);

  const addClip = useCallback((clip) => {
    setClips((current) => [clip, ...current.filter((item) => item.file !== clip.file)]);
  }, []);

  const clearHistory = useCallback(() => setClips([]), []);

  return { clips, addClip, clearHistory };
}
