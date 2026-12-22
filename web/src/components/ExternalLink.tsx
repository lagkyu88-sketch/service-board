import type { ReactNode } from "react";
import { safeUrl } from "../api.ts";

/** 새 창으로 여는 외부 링크. http(s)가 아니면 글자만 보여 줍니다. */
export default function ExternalLink({ href, children, className }: { href: string; children: ReactNode; className?: string }) {
  const url = safeUrl(href);
  if (!url) return <span className={className}>{children}</span>;
  return <a href={url} target="_blank" rel="noopener noreferrer" className={className}>{children}</a>;
}
