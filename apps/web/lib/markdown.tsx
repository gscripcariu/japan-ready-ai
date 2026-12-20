// A small, safe Markdown renderer: builds React elements only (never injects HTML from the server).
// Supports headings, paragraphs, lists, blockquotes, fenced code, tables, hr, **bold**, *em*, `code`, [links](https://…).
import { Fragment, type ReactNode } from "react";
import { PLACEHOLDER_RE, safeHttpUrl } from "./format";

let k = 0;
const key = () => `md${k++}`;

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  // order matters: code, link, bold, em, placeholder
  const re = /(`[^`]+`)|(\[([^\]]+)\]\(([^)\s]+)\))|(\*\*([^*]+)\*\*)|(__([^_]+)__)|(\*([^*\s][^*]*)\*)|(_([^_\s][^_]*)_)|(【要確認[^】]*】)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1]) out.push(<code key={key()}>{m[1].slice(1, -1)}</code>);
    else if (m[2]) {
      const href = safeHttpUrl(m[4]);
      out.push(href ? <a key={key()} href={href} target="_blank" rel="noopener noreferrer">{inline(m[3])}</a> : <span key={key()}>{m[3]}</span>);
    } else if (m[5]) out.push(<strong key={key()}>{inline(m[6])}</strong>);
    else if (m[7]) out.push(<strong key={key()}>{inline(m[8])}</strong>);
    else if (m[9]) out.push(<em key={key()}>{inline(m[10])}</em>);
    else if (m[11]) out.push(<em key={key()}>{inline(m[12])}</em>);
    else if (m[13]) out.push(<mark key={key()} className="placeholder">{m[13]}</mark>);
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  // hard line breaks ("two spaces + newline") are handled by the caller
  return out;
}

function inlineWithBreaks(text: string): ReactNode[] {
  const lines = text.split(/ {2,}\n|\\\n/);
  return lines.flatMap((l, i) => (i ? [<br key={key()} />, ...inline(l)] : inline(l)));
}

const isTableSep = (l: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
const cells = (l: string) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function Markdown({ source }: { source: string }) {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    const fence = line.match(/^```/);
    if (fence) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++;
      blocks.push(<pre key={key()}><code>{buf.join("\n")}</code></pre>);
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      const level = Math.min(h[1].length, 4);
      const content = inline(h[2].replace(/\s+#+\s*$/, ""));
      blocks.push(level === 1 ? <h1 key={key()}>{content}</h1> : level === 2 ? <h2 key={key()}>{content}</h2> : level === 3 ? <h3 key={key()}>{content}</h3> : <h4 key={key()} className="font-semibold">{content}</h4>);
      i++;
      continue;
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) { blocks.push(<hr key={key()} />); i++; continue; }
    if (line.trim().startsWith("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = cells(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(cells(lines[i++]));
      blocks.push(
        <table key={key()}>
          <thead><tr>{head.map((c) => <th key={key()}>{inline(c)}</th>)}</tr></thead>
          <tbody>{rows.map((r) => <tr key={key()}>{r.map((c) => <td key={key()}>{inline(c)}</td>)}</tr>)}</tbody>
        </table>,
      );
      continue;
    }
    if (/^\s*>/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      blocks.push(<blockquote key={key()}><Markdown source={buf.join("\n")} /></blockquote>);
      continue;
    }
    if (/^\s*([-*+])\s+/.test(line) || /^\s*\d+[.)]\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const items: string[] = [];
      while (i < lines.length && (ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*+]\s+/).test(lines[i])) {
        let item = lines[i].replace(ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*+]\s+/, "");
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) item += " " + lines[i++].trim();
        items.push(item);
      }
      const lis = items.map((it) => <li key={key()}>{inline(it)}</li>);
      blocks.push(ordered ? <ol key={key()}>{lis}</ol> : <ul key={key()}>{lis}</ul>);
      continue;
    }
    const buf: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|\s*>|\s*[-*+]\s|\s*\d+[.)]\s)/.test(lines[i]) &&
      !(lines[i].trim().startsWith("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) buf.push(lines[i++]);
    blocks.push(<p key={key()}>{inlineWithBreaks(buf.join("\n"))}</p>);
  }
  return <Fragment>{blocks}</Fragment>;
}

/** Highlights 【要確認…】 placeholders in Japanese text. */
export function HighlightPlaceholders({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(new RegExp(PLACEHOLDER_RE.source, "g"))) {
    const idx = m.index ?? 0;
    if (idx > last) parts.push(text.slice(last, idx));
    parts.push(<mark key={idx} className="placeholder">{m[0]}</mark>);
    last = idx + m[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}
