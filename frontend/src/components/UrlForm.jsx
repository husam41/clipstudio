import { ArrowUpRight, Link2, Sparkles } from 'lucide-react';

export default function UrlForm({ url, setUrl, onSubmit, disabled }) {
  function handleSubmit(event) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit}>
      <label className="field-label" htmlFor="video-url">Video URL</label>
      <div className="url-field group">
        <Link2 size={18} aria-hidden="true" className="shrink-0 text-slate-500 transition-colors group-focus-within:text-violet-300" />
        <input
          id="video-url"
          type="url"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="Paste a link from YouTube or elsewhere"
          autoComplete="url"
          required
          disabled={disabled}
        />
        <span className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-white/[.07] bg-white/[.035] px-2 py-1 text-[10px] font-semibold tracking-wide text-slate-500">URL <ArrowUpRight size={11} /></span>
      </div>
      <button className="primary-button w-full" type="submit" disabled={disabled || !url.trim()}>
        {disabled ? <span className="button-spinner" /> : <Sparkles size={17} />}
        <span>{disabled ? 'Working on your clip' : 'Make my clip'}</span>
        {!disabled && <ArrowUpRight size={16} className="ml-auto opacity-70" />}
      </button>
      <p className="text-center text-xs text-slate-500">We’ll find a standout moment and format it for vertical video.</p>
    </form>
  );
}
