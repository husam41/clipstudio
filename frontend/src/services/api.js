async function readJson(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || data.message || `Request failed (${response.status}).`);
  }
  return data;
}

export async function startClipJob(url, options) {
  const response = await fetch('/api/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, ...options }),
  });
  return readJson(response);
}

export function uploadClipJob(file, options, onProgress, onRequest) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);
    Object.entries(options).forEach(([key, value]) => formData.append(key, value));

    request.open('POST', '/api/upload');
    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    });
    request.addEventListener('load', () => {
      let data = {};
      try {
        data = JSON.parse(request.responseText);
      } catch {
        // The server may return a non-JSON error page.
      }
      if (request.status >= 200 && request.status < 300) resolve(data);
      else reject(new Error(data.error || data.message || `Request failed (${request.status}).`));
    });
    request.addEventListener('error', () => reject(new Error('The video upload failed. Check your connection and try again.')));
    request.addEventListener('abort', () => reject(new Error('Upload cancelled.')));
    onRequest?.(request);
    request.send(formData);
  });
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

export async function startDownloadJob(url) {
  const response = await fetch('/api/download', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  });
  return readJson(response);
}

export function uploadDownloadJob(file, onProgress, onRequest) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);

    request.open('POST', '/api/download');
    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    });
    request.addEventListener('load', () => {
      let data = {};
      try {
        data = JSON.parse(request.responseText);
      } catch {
        // The server may return a non-JSON error page.
      }
      if (request.status >= 200 && request.status < 300) resolve(data);
      else reject(new Error(data.error || data.message || `Request failed (${request.status}).`));
    });
    request.addEventListener('error', () => reject(new Error('The video upload failed. Check your connection and try again.')));
    request.addEventListener('abort', () => reject(new Error('Upload cancelled.')));
    onRequest?.(request);
    request.send(formData);
  });
}

export function videoUrl(file) {
  return `/api/video/${encodeURIComponent(file)}`;
}
