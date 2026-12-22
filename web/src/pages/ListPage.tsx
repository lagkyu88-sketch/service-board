import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type PostPage } from "../api.ts";
import { ErrorPanel, Loading, usePageTitle } from "../App.tsx";
import AgentPanel from "../components/AgentPanel.tsx";
import PostCard from "../components/PostCard.tsx";

export default function ListPage() {
  usePageTitle(null);
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [data, setData] = useState<PostPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState(q);

  useEffect(() => {
    let alive = true;
    setError(null);
    api.listPosts({ q, page }).then((d) => alive && setData(d)).catch((e) => alive && setError(e.message));
    return () => { alive = false; };
  }, [q, page]);
  useEffect(() => { setInput(q); }, [q]);

  function search(e: FormEvent) {
    e.preventDefault();
    const next = input.trim();
    setParams(next ? { q: next } : {});
  }
  const go = (p: number) => setParams({ ...(q ? { q } : {}), page: String(p) });

  return (
    <>
      <section className="hero">
        <h1>만든 웹 서비스를 소개해 주세요</h1>
        <p>모든 서비스는 GitHub 저장소, 데모 영상, 배포 링크, 저자, 설명을 함께 올립니다.</p>
      </section>
      <AgentPanel />
      <div className="listbar">
        <span className="muted">{data ? (q ? `"${q}" 검색 결과 ${data.total}개` : `총 ${data.total}개`) : ""}</span>
        <form role="search" onSubmit={search}>
          <input type="search" placeholder="서비스 이름·설명·저자 검색" aria-label="검색어" value={input}
            onChange={(e) => setInput(e.target.value)} />
          <button className="btn" type="submit">검색</button>
        </form>
      </div>
      {error ? <ErrorPanel message={error} /> : !data ? <Loading /> : data.posts.length ? (
        <div className="cards">{data.posts.map((p) => <PostCard key={p.id} post={p} />)}</div>
      ) : (
        <div className="empty">
          <p>{q ? "검색 결과가 없습니다." : "아직 소개된 서비스가 없습니다."}</p>
          <Link className="btn btn-primary" to="/posts/new">첫 서비스 등록하기</Link>
        </div>
      )}
      {data && data.total_pages > 1 && (
        <div className="pager">
          <button className="btn" disabled={page <= 1} onClick={() => go(page - 1)}>이전</button>
          <span className="muted">{data.page} / {data.total_pages}</span>
          <button className="btn" disabled={page >= data.total_pages} onClick={() => go(page + 1)}>다음</button>
        </div>
      )}
    </>
  );
}
