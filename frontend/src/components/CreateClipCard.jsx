import { useState } from 'react';
import { Clapperboard } from 'lucide-react';
import UrlForm from './UrlForm.jsx';

export default function CreateClipCard({ url, setUrl, file, setFile, lengthChoice, setLengthChoice, customSeconds, setCustomSeconds, aspect, setAspect, framing, setFraming, onSubmit, onDownloadSubmit, disabled }) {
  const [dragging, setDragging] = useState(false);

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);
    if (!disabled && event.dataTransfer.files?.length) setFile(event.dataTransfer.files[0]);
  }

  return (
    <section
      className={`surface-card create-clip-card p-5 sm:p-6${dragging ? ' is-dragging' : ''}`}
      onDragOver={(event) => {
        event.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
      }}
      onDrop={handleDrop}
    >
      <div className="mb-5 flex items-center gap-3">
        <div className="grid h-10 w-10 place-items-center rounded-xl border border-white/[.08] bg-white/[.04] text-violet-200">
          <Clapperboard size={19} />
        </div>
        <div>
          <h2 className="text-sm font-semibold text-white">Create a clip</h2>
          <p className="mt-0.5 text-xs text-slate-500">Paste a public link or drop a video file to get started</p>
        </div>
      </div>
      <UrlForm url={url} setUrl={setUrl} file={file} setFile={setFile} lengthChoice={lengthChoice} setLengthChoice={setLengthChoice} customSeconds={customSeconds} setCustomSeconds={setCustomSeconds} aspect={aspect} setAspect={setAspect} framing={framing} setFraming={setFraming} onSubmit={onSubmit} onDownloadSubmit={onDownloadSubmit} disabled={disabled} />
    </section>
  );
}
