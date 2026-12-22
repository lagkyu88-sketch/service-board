import { useEffect, useRef, useState } from "react";
import { api } from "../api.ts";

/** "코딩 에이전트에게 맡기기": /prompt.txt 를 보여 주고 복사합니다. */
export default function AgentPanel() {
  const [prompt, setPrompt] = useState<string | null>(null);
  const [label, setLabel] = useState("프롬프트 복사");
  const pre = useRef<HTMLPreElement>(null);

  useEffect(() => {
    api.prompt().then(setPrompt).catch(() => setPrompt("프롬프트를 불러오지 못했습니다."));
  }, []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt ?? "");
      setLabel("복사했습니다");
    } catch {
      const range = document.createRange();
      if (pre.current) range.selectNodeContents(pre.current);
      getSelection()?.removeAllRanges();
      getSelection()?.addRange(range);
      setLabel("Ctrl+C로 복사하세요");
    }
    setTimeout(() => setLabel("프롬프트 복사"), 2000);
  }

  return (
    <section className="agent" aria-labelledby="agent-title">
      <div>
        <h2 id="agent-title">코딩 에이전트에게 맡기기</h2>
        <p>
          Claude Code·Codex·Cursor 같은 코딩 에이전트에 이 프롬프트를 붙여 넣으면, 에이전트가 프로젝트를 읽고 6개 항목을
          채워 줍니다. 데모 영상이 없으면 녹화 방법부터 함께 준비하고, 글은 여러분이 내용을 확인한 뒤에만 올립니다.
        </p>
        <div className="row">
          <button className="btn btn-light" type="button" onClick={copy} disabled={!prompt}>{label}</button>
          <a className="ext" href="/llms.txt" target="_blank" rel="noopener">llms.txt 보기 ↗</a>
        </div>
      </div>
      <pre ref={pre} tabIndex={0} aria-label="코딩 에이전트에게 줄 프롬프트">{prompt ?? "불러오는 중…"}</pre>
    </section>
  );
}
