import { Check, Circle, Download, FileVideo2, LoaderCircle, Scissors, Sparkles, Subtitles, X } from 'lucide-react';

const stages = [
  { id: 'uploading', label: 'Uploading', icon: FileVideo2 },
  { id: 'downloading', label: 'Downloading', icon: Download },
  { id: 'transcribing', label: 'Transcribing', icon: Subtitles },
  { id: 'picking', label: 'Finding the moment', icon: Sparkles },
  { id: 'cutting', label: 'Rendering clip', icon: Scissors },
];

const aspectLabels = { vertical: 'Vertical 9:16', square: 'Square 1:1', portrait: 'Portrait 4:5', landscape: 'Landscape 16:9' };

export default function ProgressCard({ status, settings, onCancel, cancelling }) {
  const isFullDownload = status?.kind === 'download';
  const visibleStages = isFullDownload
    ? stages.filter((stage) => stage.id === (status?.stage === 'uploading' ? 'uploading' : 'downloading'))
    : status?.stage === 'uploading' ? stages.slice(0, 1) : stages.slice(1);
  const activeIndex = visibleStages.findIndex((stage) => stage.id === status?.stage);
  const progress = Math.max(0, Math.min(100, Number(status?.progress) || 0));

  return (
    <section className="surface-card animate-rise p-5 sm:p-6" aria-live="polite">
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <div className="eyebrow mb-2">IN PROGRESS</div>
          <h2 className="text-lg font-semibold tracking-tight text-white">{isFullDownload ? 'Downloading full video' : status?.stage === 'uploading' ? 'Uploading your video' : 'Making your clip'}</h2>
          <p className="mt-1 text-sm text-slate-400">{status?.message || 'Getting things ready…'}</p>
        </div>
        <div className="progress-number">{Math.round(progress)}<span>%</span></div>
      </div>

      <div className="progress-track mb-5" role="progressbar" aria-label={`${status?.stage || 'Job'} progress`} aria-valuenow={progress} aria-valuemin="0" aria-valuemax="100">
        <div className="progress-fill" style={{ width: `${progress}%` }} />
      </div>

      {isFullDownload && (status?.speed || status?.time_left) && (
        <div className="mb-4 flex gap-3 text-xs text-slate-400">
          {status?.speed && <span>Speed: {status.speed}</span>}
          {status?.time_left && <span>Time left: {status.time_left}</span>}
        </div>
      )}

      {!isFullDownload && settings && (
        <div className="mb-4 flex flex-wrap gap-2">
          <span className="settings-chip">{settings.clip_seconds}s</span>
          <span className="settings-chip">{aspectLabels[settings.aspect]}</span>
          <span className="settings-chip">{settings.framing === 'follow' ? 'Follow speaker' : 'Fit whole video'}</span>
        </div>
      )}

      {!isFullDownload && status?.selection_method && (
        <p className="mb-4 text-xs text-slate-400">
          Moment selection: <span className="text-slate-200">{status.selection_method}</span>
        </p>
      )}

      <div className={`grid grid-cols-2 gap-2 ${visibleStages.length === 1 ? 'sm:grid-cols-1' : 'sm:grid-cols-4'}`}>
        {visibleStages.map((stage, index) => {
          const Icon = index < activeIndex ? Check : index === activeIndex ? LoaderCircle : Circle;
          const state = index < activeIndex ? 'complete' : index === activeIndex ? 'active' : 'waiting';
          return (
            <div className={`stage-item stage-${state}`} key={stage.id}>
              <Icon size={15} className={state === 'active' ? 'animate-spin-slow' : ''} />
              <span>{stage.label}</span>
            </div>
          );
        })}
      </div>

      <div className="mt-5 flex items-center justify-between border-t border-white/[.07] pt-4">
        <span className="text-xs text-slate-500">You can safely cancel this job.</span>
        <button className="cancel-button" onClick={onCancel} disabled={cancelling} type="button">
          <X size={14} /> {cancelling ? 'Cancelling…' : 'Cancel'}
        </button>
      </div>
    </section>
  );
}
