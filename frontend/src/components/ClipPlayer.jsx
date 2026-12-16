import { ArrowDownToLine, Clapperboard, Play } from 'lucide-react';

export default function ClipPlayer({ clip }) {
  if (!clip) return null;

  return (
    <section className="surface-card animate-rise overflow-hidden p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="eyebrow mb-1">YOUR NEW CLIP</div>
          <h2 className="text-lg font-semibold tracking-tight text-white">Ready to share</h2>
        </div>
        <div className="flex flex-wrap gap-2">
          {clip.sourceDownloadUrl && (
            <a className="secondary-button" href={clip.sourceDownloadUrl} download={clip.sourceFile}>
              <ArrowDownToLine size={16} /><span>Original video</span>
            </a>
          )}
          <a className="secondary-button" href={clip.url} download={clip.file}>
            <ArrowDownToLine size={16} /><span>Download clip</span>
          </a>
        </div>
      </div>
      <div className="player-wrap">
        <video key={clip.url} className="clip-video" src={clip.url} controls playsInline preload="metadata">
          Your browser does not support video playback.
        </video>
        <div className="player-badge"><Play size={11} fill="currentColor" /> 9:16 VERTICAL</div>
      </div>
      <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">
        <Clapperboard size={14} /> 1080 × 1920 <span className="text-slate-700">·</span> 30 seconds
      </div>
    </section>
  );
}
