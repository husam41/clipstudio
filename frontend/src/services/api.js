async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || data.message || `Request failed (${response.status}).`);
  }
  return data;
}

export async function startClipJob(url) {
  const response = await fetch('/api/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  });
  return readJson(response);
}

export async function getJobStatus(jobId) {
  const response = await fetch(`/api/status/${encodeURIComponent(jobId)}`);
  return readJson(response);
}

export async function cancelClipJob(jobId) {
  const response = await fetch(`/api/cancel/${encodeURIComponent(jobId)}`, { method: 'POST' });
  return readJson(response);
}

export function clipUrl(file) {
  return `/api/clip/${encodeURIComponent(file)}`;
}

export function sourceDownloadUrl(file) {
  return `/api/source/${encodeURIComponent(file)}`;
}
