import { parseVideo } from "../api.ts";

export default function VideoPlayer({ url, title }: { url: string; title: string }) {
  const v = parseVideo(url);
  if (!v) return null;
  if (v.kind === "file") {
    return (
      <div className="player">
        <video src={`${v.src}#t=2`} controls preload="metadata" playsInline aria-label={`${title} 데모 영상`} />
      </div>
    );
  }
  return (
    <div className="player">
      <iframe src={v.embed} title={`${title} 데모 영상`} allow="fullscreen; picture-in-picture" allowFullScreen
        loading="lazy" referrerPolicy="strict-origin-when-cross-origin" />
    </div>
  );
}
