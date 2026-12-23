import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, POST_FIELDS, type PostFields } from "../api.ts";
import { ErrorPanel, Loading, usePageTitle } from "../App.tsx";
import AgentPanel from "../components/AgentPanel.tsx";
import { useAuth } from "../auth.tsx";

const EMPTY: PostFields = { title: "", author: "", deploy_url: "", github_url: "", demo_url: "", description: "" };

/** 서비스 등록(/posts/new)과 수정(/posts/:id/edit) */
export default function PostFormPage() {
  const { id } = useParams();
  const editing = id !== undefined;
  usePageTitle(editing ? "서비스 수정" : "서비스 등록");
  const navigate = useNavigate();
  const [values, setValues] = useState<PostFields | null>(editing ? null : EMPTY);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mine, setMine] = useState(false);
  const auth = useAuth();

  useEffect(() => {
    if (!editing) { setValues(EMPTY); return; }
    api.getPost(id, false)
      .then((p) => {
        setMine(p.mine);
        setValues({ title: p.title, author: p.author, deploy_url: p.deploy_url, github_url: p.github_url,
          demo_url: p.demo_url, description: p.description });
      })
      .catch((e) => setLoadError(e.message));
  }, [id, editing]);

  // 로그인했으면 새 글의 저자 칸을 계정 이름으로 채웁니다(바꿀 수 있음).
  useEffect(() => {
    if (!editing && auth.user) setValues((v) => (v && !v.author ? { ...v, author: auth.user!.name } : v));
  }, [editing, auth.user]);

  // 로그인한 상태로 새 글을 쓰거나, 내 글(로그인해서 쓴 글)을 고칠 때는 비밀번호가 필요 없습니다.
  const needPassword = editing ? !mine : !auth.user;

  if (loadError) return <ErrorPanel message={loadError} />;
  if (!values) return <Loading />;
  const set = (key: keyof PostFields, value: string) => setValues({ ...values, [key]: value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const pw = needPassword ? password : undefined;
      const saved = editing ? await api.updatePost(id, { ...values!, password: pw }) : await api.createPost({ ...values!, password: pw });
      navigate(`/posts/${saved.id}`);
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const field = (f: (typeof POST_FIELDS)[number]) => (
    <div key={f.key}>
      <label htmlFor={`f-${f.key}`}>{f.label}</label>
      <input id={`f-${f.key}`} type={f.url ? "url" : "text"} placeholder={f.placeholder} required maxLength={f.max}
        value={values[f.key]} onChange={(e) => set(f.key, e.target.value)} />
      {f.hint && <div className="hint">{f.hint}</div>}
    </div>
  );
  const [title, author, deploy, github, demo] = POST_FIELDS;

  return (
    <>
      <h1 className="page-title">{editing ? "서비스 수정" : "서비스 등록"}</h1>
      {!editing && <AgentPanel />}
      <form className="post-form panel" onSubmit={submit}>
        {field(title)}
        {field(author)}
        <div className="grid2">{field(deploy)}{field(github)}</div>
        {field(demo)}
        <div>
          <label htmlFor="f-description">설명</label>
          <textarea id="f-description" required maxLength={10000} value={values.description}
            placeholder="어떤 서비스인지, 어떤 문제를 푸는지, 주요 기능, 기술 스택, 써 보는 방법을 적어 주세요."
            onChange={(e) => set("description", e.target.value)} />
          <div className="hint">일반 텍스트로 적습니다. 줄바꿈은 그대로 보입니다.</div>
        </div>
        {needPassword ? (
          <div>
            <label htmlFor="f-password">비밀번호</label>
            <input id="f-password" type="password" required minLength={4} maxLength={100} value={password}
              autoComplete={editing ? "current-password" : "new-password"} onChange={(e) => setPassword(e.target.value)} />
            <div className="hint">
              {editing ? "등록할 때 정한 비밀번호" : "수정·삭제할 때 필요합니다 (4자 이상)"}
              {!editing && auth.enabled && <> · <button type="button" className="linklike" onClick={auth.login}>Google로 로그인</button>하면 비밀번호 없이 내 계정으로 관리합니다.</>}
            </div>
          </div>
        ) : (
          <p className="owner-note">
            {editing ? "내 계정으로 쓴 글이라 비밀번호 없이 저장합니다." : <><b>{auth.user?.email}</b> 계정으로 등록합니다. 수정·삭제는 이 계정으로 로그인해서 합니다.</>}
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="form-actions">
          <Link className="btn" to={editing ? `/posts/${id}` : "/"}>취소</Link>
          <button className="btn btn-primary" type="submit" disabled={busy}>{editing ? "저장" : "등록"}</button>
        </div>
      </form>
    </>
  );
}
