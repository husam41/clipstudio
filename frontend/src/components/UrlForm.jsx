import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Download, FileVideo2, Link2, Sparkles, X } from 'lucide-react';

const aspectOptions = [
  { id: 'vertical', label: 'Vertical', ratio: '9:16', resolution: '1080 × 1920', use: 'Phones' },
  { id: 'square', label: 'Square', ratio: '1:1', resolution: '1080 × 1080', use: 'Social feeds' },
  { id: 'portrait', label: 'Portrait', ratio: '4:5', resolution: '1080 × 1350', use: 'Portrait posts' },
  { id: 'landscape', label: 'Landscape', ratio: '16:9', resolution: '1920 × 1080', use: 'Laptops & movies' },
];

export default function UrlForm({ url, setUrl, file, setFile, lengthChoice, setLengthChoice, customSeconds, setCustomSeconds, aspect, setAspect, framing, setFraming, onSubmit, onDownloadSubmit, disabled }) {
  const fileInputRef = useRef(null);
  const [fileIsWidescreen, setFileIsWidescreen] = useState(false);
  const customIsValid = Number(customSeconds) >= 1 && Number(customSeconds) <= 180;

  useEffect(() => {
    setFileIsWidescreen(false);
    if (!file) return undefined;
    const media = document.createElement('video');
    const objectUrl = URL.createObjectURL(file);
    media.preload = 'metadata';
    media.onloadedmetadata = () => setFileIsWidescreen(Math.abs(media.videoWidth / media.videoHeight - 16 / 9) < 0.01);
    media.src = objectUrl;
    return () => URL.revokeObjectURL(objectUrl);
  }, [file]);

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit}>
      <label className="field-label" htmlFor="video-url">Video URL</label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <div className="url-field group min-w-0 flex-1">
          <Link2 size={18} aria-hidden="true" className="shrink-0 text-slate-500 transition-colors group-focus-within:text-violet-300" />
          <input
            id="video-url"
            type="url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            placeholder="Paste a link from YouTube or elsewhere"
            autoComplete="url"
            disabled={disabled}
          />
          <span className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-white/[.07] bg-white/[.035] px-2 py-1 text-[10px] font-semibold tracking-wide text-slate-500">URL <ArrowUpRight size={11} /></span>
        </div>
        <input
          ref={fileInputRef}
          type="file"
          accept="video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.mov,.mkv,.webm,.avi"
          className="sr-only"
          aria-label="Choose a video file"
          disabled={disabled}
          onChange={(event) => setFile(event.target.files?.[0] || null)}
        />
        <button className="upload-choice" type="button" onClick={() => fileInputRef.current?.click()} disabled={disabled}>
          <FileVideo2 size={16} /> <span>Choose from your computer</span>
        </button>
      </div>

      {file && (
        <div className="selected-file" title={file.name}>
          <FileVideo2 size={16} className="shrink-0 text-violet-300" />
          <span className="min-w-0 flex-1 truncate">{file.name}</span>
          <span className="shrink-0 text-[10px] text-slate-500">{(file.size / (1024 * 1024)).toFixed(1)} MB</span>
          <button className="remove-file" type="button" aria-label="Remove selected video" title="Remove selected video" disabled={disabled} onClick={() => {
            setFile(null);
            if (fileInputRef.current) fileInputRef.current.value = '';
          }}>
            <X size={14} />
          </button>
        </div>
      )}

      <div className="space-y-2">
        <label className="field-label" htmlFor="clip-length">Clip length</label>
        <div className="flex flex-wrap items-center gap-2">
          <select id="clip-length" className="settings-select flex-1" value={lengthChoice} disabled={disabled} onChange={(event) => setLengthChoice(event.target.value)}>
            <option value="15">15 seconds</option>
            <option value="30">30 seconds</option>
            <option value="45">45 seconds</option>
            <option value="60">60 seconds</option>
            <option value="custom">Custom</option>
          </select>
          {lengthChoice === 'custom' && (
            <label className="custom-seconds-wrap">
              <input className="settings-input" type="number" min="1" max="180" step="1" value={customSeconds} disabled={disabled} onChange={(event) => setCustomSeconds(event.target.value)} aria-label="Custom clip length in seconds" />
              <span>sec</span>
            </label>
          )}
        </div>
        {lengthChoice === 'custom' && !customIsValid && <p className="text-[10px] text-rose-300">Enter a length from 1 to 180 seconds.</p>}
      </div>

      <fieldset className="space-y-2">
        <legend className="field-label">Output shape</legend>
        <div className="grid grid-cols-2 gap-2">
          {aspectOptions.map((option) => (
            <button
              key={option.id}
              className={`aspect-option${aspect === option.id ? ' is-selected' : ''}`}
              type="button"
              aria-pressed={aspect === option.id}
              disabled={disabled}
              onClick={() => setAspect(option.id)}
            >
              <span className={`aspect-frame frame-${option.id}`} aria-hidden="true" />
              <span className="min-w-0 text-left"><span className="block text-xs font-semibold">{option.label} <span className="text-slate-500">{option.ratio}</span></span><span className="mt-0.5 block text-[9px] text-slate-500">{option.resolution} · {option.use}</span></span>
            </button>
          ))}
        </div>
      </fieldset>

      {!(aspect === 'landscape' && fileIsWidescreen) && (
        <fieldset className="space-y-2">
          <legend className="field-label">Framing</legend>
          <div className="grid grid-cols-2 gap-2">
            <button className={`framing-option${framing === 'fit' ? ' is-selected' : ''}`} type="button" aria-pressed={framing === 'fit'} disabled={disabled} onClick={() => setFraming('fit')}>
              <span className="block text-xs font-semibold">Fit whole video</span><span className="mt-1 block text-[10px] leading-4 text-slate-500">Keep every part of the frame visible</span>
            </button>
            <button className={`framing-option${framing === 'follow' ? ' is-selected' : ''}`} type="button" aria-pressed={framing === 'follow'} disabled={disabled} onClick={() => setFraming('follow')}>
              <span className="block text-xs font-semibold">Follow speaker</span><span className="mt-1 block text-[10px] leading-4 text-slate-500">Track the main face in frame</span>
            </button>
          </div>
        </fieldset>
      )}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <button className="primary-button w-full" type="submit" disabled={disabled || (!file && !url.trim()) || (lengthChoice === 'custom' && !customIsValid)}>
          {disabled ? <span className="button-spinner" /> : <Sparkles size={17} />}
          <span>{disabled ? 'Working' : 'Make my clip'}</span>
          {!disabled && <ArrowUpRight size={16} className="ml-auto opacity-70" />}
        </button>
        <button className="secondary-action-button w-full" type="button" onClick={onDownloadSubmit} disabled={disabled || (!file && !url.trim())}>
          <Download size={17} />
          <span>Download full video</span>
        </button>
      </div>
      <p className="text-center text-xs text-slate-500">We’ll find a standout moment and format it for vertical video.</p>
    </form>
  );
}
