import { Link } from "react-router-dom";
import { formatDate, parseVideo, type PostSummary } from "../api.ts";
import ExternalLink from "./ExternalLink.tsx";
import VerifiedBadge from "./VerifiedBadge.tsx";

function Thumb({ post }: { post: PostSummary }) {
  const v = parseVideo(post.demo_url);
  const to = `/posts/${post.id}`;
  if (v?.kind === "youtube") {
    return <Link className="thumb" to={to}><img src={v.thumb} alt={`${post.title} 데모 영상 썸네일`} loading="lazy" /></Link>;
  }
  if (v?.kind === "file") {
    // 녹화 첫 장면은 로딩 화면인 경우가 많아 2초 지점을 보여 줍니다.
    return (
      <Link className="thumb" to={to} aria-label={`${post.title} 데모 영상 첫 장면`}>
        <video src={`${v.src}#t=2`} preload="metadata" muted playsInline aria-hidden="true" />
      </Link>
    );
  }
  return <Link className="thumb" to={to}><span className="placeholder">▶ 데모 영상</span></Link>;
}

export default function PostCard({ post }: { post: PostSummary }) {
  return (
    <article className="card">
      <Thumb post={post} />
      <div className="body">
        <h2><Link to={`/posts/${post.id}`}>{post.title}</Link></h2>
        <div className="meta">{post.author}{post.verified && <VerifiedBadge />} · {formatDate(post.created_at)}</div>
        <p className="excerpt">{(post.summary ?? "").replace(/\s+/g, " ").trim()}</p>
        <div className="foot">
          <ExternalLink href={post.deploy_url}>서비스 열기 ↗</ExternalLink>
          <ExternalLink href={post.github_url}>GitHub ↗</ExternalLink>
          <span className="views">조회 {post.views}</span>
        </div>
      </div>
    </article>
  );
}
