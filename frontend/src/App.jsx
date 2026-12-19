import BrandHeader from './components/BrandHeader.jsx';
import ClipPlayer from './components/ClipPlayer.jsx';
import CreateClipCard from './components/CreateClipCard.jsx';
import ErrorMessage from './components/ErrorMessage.jsx';
import FeedFeature from './components/FeedFeature.jsx';
import HeroIntro from './components/HeroIntro.jsx';
import History from './components/History.jsx';
import ProgressCard from './components/ProgressCard.jsx';
import useClipMaker from './hooks/useClipMaker.js';
import useSessionHistory from './hooks/useSessionHistory.js';

export default function App() {
  const { clips, addClip, clearHistory } = useSessionHistory();
  const clipMaker = useClipMaker(addClip);

  function clearClipHistory() {
    clearHistory();
    clipMaker.dismissClip();
  }

  return (
    <div className="relative min-h-screen overflow-hidden px-4 pb-14 pt-6 sm:px-6 sm:pt-10">
      <div className="app-bg" />
      <div className="pointer-events-none absolute -left-36 top-64 h-72 w-72 rounded-full bg-violet-700/10 blur-[120px]" />
      <div className="pointer-events-none absolute -right-36 top-[34rem] h-72 w-72 rounded-full bg-blue-600/10 blur-[120px]" />
      <BrandHeader />

      <main id="top" className="relative mx-auto mt-10 grid max-w-5xl gap-5 lg:mt-16 lg:grid-cols-[minmax(0,1.05fr)_minmax(320px,.75fr)] lg:items-start">
        <div className="space-y-5">
          <HeroIntro />
          <CreateClipCard url={clipMaker.url} setUrl={clipMaker.setUrl} file={clipMaker.selectedFile} setFile={clipMaker.setSelectedFile} lengthChoice={clipMaker.lengthChoice} setLengthChoice={clipMaker.setLengthChoice} customSeconds={clipMaker.customSeconds} setCustomSeconds={clipMaker.setCustomSeconds} aspect={clipMaker.aspect} setAspect={clipMaker.setAspect} framing={clipMaker.framing} setFraming={clipMaker.setFraming} onSubmit={clipMaker.makeClip} disabled={clipMaker.isRunning} />
          <ErrorMessage message={clipMaker.error} />
          {clipMaker.isRunning && <ProgressCard status={clipMaker.uploading ? { stage: 'uploading', progress: clipMaker.uploadProgress, message: `Uploading video: ${clipMaker.uploadProgress}%` } : clipMaker.status} settings={clipMaker.clipSettings} onCancel={clipMaker.cancelJob} cancelling={clipMaker.cancelling} />}
          {clipMaker.currentClip && <ClipPlayer clip={clipMaker.currentClip} />}
          <p className="px-1 text-[10px] leading-5 text-slate-600">By creating a clip, you confirm you have permission to use the video.</p>
        </div>

        <div className="space-y-5 lg:pt-1">
          <FeedFeature />
          <History clips={clips} onPlay={clipMaker.selectClip} onClear={clearClipHistory} />
          <div className="flex items-center justify-center gap-1.5 text-[10px] text-slate-600">
            <span>Made for creators</span><span>·</span><span>1080p vertical exports</span>
          </div>
        </div>
      </main>

      <footer className="relative mx-auto mt-12 max-w-5xl border-t border-white/[.05] pt-5 text-center text-[10px] text-slate-700">
        CLIP STUDIO <span className="mx-1.5">·</span> MAKE THE MOMENT MATTER
      </footer>
    </div>
  );
}
