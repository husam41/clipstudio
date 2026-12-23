import { ArrowDownToLine, Clock3, Play, Trash2, Video } from 'lucide-react';

function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value));
}

export default function History({ clips, onPlay, onClear }) {
  return (
    <section className="surface-card p-5 sm:p-6">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <div className="eyebrow mb-1">YOUR WORKSPACE</div>
          <h2 className="text-lg font-semibold tracking-tight text-white">Recent clips <span className="ml-1 text-sm font-medium text-slate-500">{clips.length}</span></h2>
        </div>
        {clips.length > 0 && (
          <button className="icon-button" type="button" title="Clear history" aria-label="Clear history" onClick={onClear}>
            <Trash2 size={15} />
          </button>
        )}
      </div>

      {clips.length === 0 ? (
        <div className="empty-history">
          <div className="empty-icon"><Video size={19} /></div>
          <div className="text-sm font-medium text-slate-300">Your clips will show up here</div>
          <p className="mt-1 text-xs text-slate-500">Make your first clip to start a collection.</p>
        </div>
      ) : (
        <ul className="divide-y divide-white/[.06]">
          {clips.map((clip) => (
            <li className="history-row" key={clip.file}>
              <button className="history-play" type="button" onClick={() => onPlay(clip)} aria-label={`Play ${clip.file}`}>
                <Play size={15} fill="currentColor" />
              </button>
              <button className="min-w-0 flex-1 text-left" type="button" onClick={() => onPlay(clip)}>
                <span className="block truncate text-sm font-medium text-slate-200">{clip.title || 'Untitled clip'}</span>
                <span className="mt-1 flex items-center gap-1 text-[11px] text-slate-500"><Clock3 size={11} /> {formatDate(clip.createdAt)}</span>
              </button>
              <span className="rounded-md border border-white/[.07] px-2 py-1 text-[10px] font-semibold tracking-wide text-slate-500">{clip.kind === 'full_video' ? 'Full video' : '9:16'}</span>
              {clip.sourceDownloadUrl && (
                <a className="icon-button" href={clip.sourceDownloadUrl} download={clip.sourceFile} title="Download original video" aria-label={`Download original video for ${clip.file}`}>
                  <Video size={15} />
                </a>
              )}
              <a className="icon-button" href={clip.url} download={clip.file} title={clip.kind === 'full_video' ? 'Download full video' : 'Download clip'} aria-label={`Download ${clip.file}`}>
                <ArrowDownToLine size={15} />
              </a>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
