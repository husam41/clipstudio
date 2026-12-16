import { Check, Circle, Download, LoaderCircle, Scissors, Sparkles, Subtitles, X } from 'lucide-react';

const stages = [
  { id: 'downloading', label: 'Downloading', icon: Download },
  { id: 'transcribing', label: 'Transcribing', icon: Subtitles },
  { id: 'picking', label: 'Finding the moment', icon: Sparkles },
  { id: 'cutting', label: 'Rendering clip', icon: Scissors },
];

export default function ProgressCard({ status, onCancel, cancelling }) {
  const activeIndex = stages.findIndex((stage) => stage.id === status?.stage);
  const progress = Math.max(0, Math.min(100, Number(status?.progress) || 0));

  return (
    <section className="surface-card animate-rise p-5 sm:p-6" aria-live="polite">
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <div className="eyebrow mb-2">IN PROGRESS</div>
          <h2 className="text-lg font-semibold tracking-tight text-white">Making your clip</h2>
          <p className="mt-1 text-sm text-slate-400">{status?.message || 'Getting things ready…'}</p>
        </div>
        <div className="progress-number">{Math.round(progress)}<span>%</span></div>
      </div>

      <div className="progress-track mb-5" role="progressbar" aria-label={`${status?.stage || 'Job'} progress`} aria-valuenow={progress} aria-valuemin="0" aria-valuemax="100">
        <div className="progress-fill" style={{ width: `${progress}%` }} />
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stages.map((stage, index) => {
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
