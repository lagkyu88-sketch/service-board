import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, shortUrl, type Post } from "../api.ts";
import { ErrorPanel, Loading, usePageTitle } from "../App.tsx";
import ExternalLink from "../components/ExternalLink.tsx";
import VideoPlayer from "../components/VideoPlayer.tsx";
import VerifiedBadge from "../components/VerifiedBadge.tsx";
import { useAuth } from "../auth.tsx";

/** 내 글 삭제: 비밀번호 없이 한 번 더 확인만 받습니다. */
function OwnerDeleteBox({ postId }: { postId: number }) {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function remove() {
    setBusy(true); setError(null);
    try { await api.deletePost(postId); navigate("/"); }
    catch (ex) { setError((ex as Error).message); }
    finally { setBusy(false); }
  }
  return (
    <details className="delete">
      <summary className="btn btn-danger-text">삭제</summary>
      <div className="delete-box">
        <div className="row">
          <span>이 소개글과 댓글을 모두 지웁니다.</span>
          <button className="btn btn-primary" type="button" onClick={() => void remove()} disabled={busy}>삭제 확인</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </details>
  );
}

/** 삭제: 버튼을 누르면 그 자리에서 비밀번호 칸이 열리고, 오류도 그 아래에 보여 줍니다. */
function DeleteBox({ postId }: { postId: number }) {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      await api.deletePost(postId, password);
      navigate("/");
    } catch (ex) {
      setError((ex as Error).message);
      input.current?.select();
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="delete" onToggle={(e) => (e.currentTarget as HTMLDetailsElement).open && input.current?.focus()}>
      <summary className="btn btn-danger-text">삭제</summary>
      <form className="delete-box" onSubmit={submit}>
        <div className="row">
          <input ref={input} type="password" placeholder="비밀번호" aria-label="삭제 비밀번호" required autoComplete="current-password"
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="btn btn-primary" type="submit" disabled={busy}>삭제 확인</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </details>
  );
}

function Comments({ post, onAdded }: { post: Post; onAdded: () => void }) {
  const { user } = useAuth();
  const [author, setAuthor] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      await api.addComment(post.id, content, author);
      setContent("");
      onAdded();
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel comments">
      <h2>댓글 {post.comments.length}</h2>
      {post.comments.map((c) => (
        <div className="comment" key={c.id}>
          <div className="comment-head">
            <span><b>{c.author}</b>{c.verified && <VerifiedBadge />}<span className="muted"> · {formatDate(c.created_at)}</span></span>
            {c.mine && (
              <button className="btn btn-small btn-danger-text" type="button"
                onClick={() => { if (window.confirm("이 댓글을 지울까요?")) api.deleteComment(c.id).then(onAdded).catch((e) => setError(e.message)); }}>
                삭제
              </button>
            )}
          </div>
          <p>{c.content}</p>
        </div>
      ))}
      <form className="comment-form" onSubmit={submit}>
        {user
          ? <p className="muted comment-as"><b>{user.name}</b> 이름으로 댓글을 답니다.</p>
          : <input placeholder="이름 (비우면 익명)" aria-label="이름 (비우면 익명)" maxLength={50} value={author}
              onChange={(e) => setAuthor(e.target.value)} />}
        <textarea placeholder="써 본 소감이나 피드백을 남겨 주세요" aria-label="댓글 내용" required maxLength={2000}
          value={content} onChange={(e) => setContent(e.target.value)} />
        {error && <p className="error" role="alert">{error}</p>}
        <div className="submit"><button className="btn btn-primary" type="submit" disabled={busy}>댓글 등록</button></div>
      </form>
    </section>
  );
}

export default function DetailPage() {
  const { id = "" } = useParams();
  const [post, setPost] = useState<Post | null>(null);
  const [error, setError] = useState<string | null>(null);
  usePageTitle(post?.title ?? null);

  const load = useCallback((countView: boolean) => {
    api.getPost(id, countView).then(setPost).catch((e) => setError(e.message));
  }, [id]);
  const counted = useRef<string | null>(null);
  useEffect(() => {
    // StrictMode의 이중 실행에도 조회수는 한 번만 올립니다.
    const first = counted.current !== id;
    counted.current = id;
    setPost(null); setError(null);
    load(first);
  }, [id, load]);

  if (error) return <ErrorPanel message={error} />;
  if (!post) return <Loading />;
  return (
    <>
      <article className="panel detail">
        <h1>{post.title}</h1>
        <div className="meta">
          <span>저자 <b>{post.author}</b>{post.verified && <VerifiedBadge />}</span>
          <span>{formatDate(post.created_at)}</span>
          <span>조회 {post.views}</span>
        </div>
        <VideoPlayer url={post.demo_url} title={post.title} />
        <div className="links">
          <div className="linkbox"><small>배포 링크</small><ExternalLink href={post.deploy_url}>{shortUrl(post.deploy_url)} ↗</ExternalLink></div>
          <div className="linkbox"><small>GitHub</small><ExternalLink href={post.github_url}>{shortUrl(post.github_url)} ↗</ExternalLink></div>
          <div className="linkbox"><small>데모 영상</small><ExternalLink href={post.demo_url}>{shortUrl(post.demo_url)} ↗</ExternalLink></div>
        </div>
        <h2>설명</h2>
        <p className="desc">{post.description}</p>
        <div className="actions">
          <Link className="btn" to="/">목록</Link>
          {(!post.verified || post.mine) && <Link className="btn" to={`/posts/${post.id}/edit`}>수정</Link>}
          {post.mine ? <OwnerDeleteBox postId={post.id} /> : !post.verified && <DeleteBox postId={post.id} />}
        </div>
      </article>
      <Comments post={post} onAdded={() => load(false)} />
    </>
  );
}
