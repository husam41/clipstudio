export default function FeedFeature() {
  return (
    <div className="hidden rounded-2xl border border-white/[.06] bg-gradient-to-br from-white/[.035] to-transparent p-5 lg:block">
      <div className="mb-3 flex items-center justify-between">
        <div className="eyebrow">MADE FOR THE FEED</div>
        <span className="rounded-md border border-white/[.08] px-2 py-1 text-[9px] font-bold tracking-wider text-slate-500">9:16</span>
      </div>
      <div className="flex items-center gap-3">
        <div className="flex h-12 w-9 items-center justify-center rounded-md border border-violet-300/20 bg-gradient-to-b from-violet-500/15 to-blue-500/10">
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true">
            <path d="m9 6 9 6-9 6V6Z" fill="currentColor" className="text-violet-200" />
          </svg>
        </div>
        <div>
          <p className="text-xs font-medium text-slate-300">Vertical by design</p>
          <p className="mt-1 text-[11px] text-slate-500">Optimized for short-form platforms</p>
        </div>
      </div>
    </div>
  );
}
