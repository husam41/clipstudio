import { WandSparkles } from 'lucide-react';

export default function HeroIntro() {
  return (
    <section className="mb-7 px-1 sm:mb-9">
      <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-violet-300/15 bg-violet-400/[.06] px-3 py-1.5 text-[10px] font-semibold tracking-wide text-violet-200">
        <WandSparkles size={13} /> LONG VIDEO IN. GREAT CLIP OUT.
      </div>
      <h1 className="font-display max-w-xl text-[2.55rem] font-semibold leading-[1.08] tracking-[-.055em] text-white sm:text-5xl">
        Make every second <span className="bg-gradient-to-r from-violet-300 via-indigo-300 to-blue-300 bg-clip-text text-transparent">count.</span>
      </h1>
      <p className="mt-4 max-w-md text-sm leading-6 text-slate-400 sm:text-[15px]">
        Turn a video into a vertical highlight, ready for the feed. Drop in a link and let the good moment find you.
      </p>
    </section>
  );
}
