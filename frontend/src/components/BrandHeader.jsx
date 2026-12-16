import { Aperture } from 'lucide-react';

export default function BrandHeader() {
  return (
    <header className="relative mx-auto flex max-w-5xl items-center justify-between">
      <a href="#top" className="flex items-center gap-2.5 text-white no-underline" aria-label="Clip Studio home">
        <span className="grid h-9 w-9 place-items-center rounded-xl border border-violet-300/20 bg-gradient-to-br from-violet-500/25 to-blue-500/20 text-violet-200 shadow-lg shadow-violet-950/30">
          <Aperture size={19} />
        </span>
        <span className="font-display text-sm font-bold tracking-tight">clip<span className="text-violet-300">studio</span></span>
      </a>
      <div className="hidden items-center gap-2 rounded-full border border-white/[.08] bg-white/[.025] px-3 py-1.5 text-[10px] font-medium tracking-wide text-slate-400 sm:flex">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,.65)]" />
        AI-POWERED CLIPPING
      </div>
    </header>
  );
}
