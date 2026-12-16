import { Clapperboard } from 'lucide-react';
import UrlForm from './UrlForm.jsx';

export default function CreateClipCard({ url, setUrl, onSubmit, disabled }) {
  return (
    <section className="surface-card p-5 sm:p-6">
      <div className="mb-5 flex items-center gap-3">
        <div className="grid h-10 w-10 place-items-center rounded-xl border border-white/[.08] bg-white/[.04] text-violet-200">
          <Clapperboard size={19} />
        </div>
        <div>
          <h2 className="text-sm font-semibold text-white">Create a clip</h2>
          <p className="mt-0.5 text-xs text-slate-500">Paste a public video link to get started</p>
        </div>
      </div>
      <UrlForm url={url} setUrl={setUrl} onSubmit={onSubmit} disabled={disabled} />
    </section>
  );
}
