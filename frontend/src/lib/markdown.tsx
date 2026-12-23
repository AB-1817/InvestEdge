import type { ReactNode } from "react";

/**
 * Small, safe markdown renderer for model output and legal text.
 * Supports **bold**, *italic*, `code`, #/##/### headings, - and 1. lists, --- rules,
 * pipe tables, and <br> inside table cells. Never injects HTML: everything is text nodes.
 */
const BR = /<br\s*\/?>/gi;

function inline(line: string, key: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let n = 0;
  while ((m = re.exec(line))) {
    if (m.index > last) parts.push(line.slice(last, m.index));
    const tok = m[0];
    const k = `${key}-${n++}`;
    if (tok.startsWith("**")) parts.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) parts.push(<code key={k} className="md-code">{tok.slice(1, -1)}</code>);
    else parts.push(<em key={k}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < line.length) parts.push(line.slice(last));
  return parts;
}

function cell(text: string, key: string): ReactNode[] {
  const lines = text.split(BR);
  return lines.flatMap((l, i) => (i === 0 ? inline(l.trim(), `${key}-${i}`) : [<br key={`${key}-br${i}`} />, ...inline(l.trim(), `${key}-${i}`)]));
}

const isTableRow = (l: string) => /^\s*\|.*\|\s*$/.test(l);
const isDivider = (l: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
const splitRow = (l: string) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function renderMarkdown(text: string): ReactNode[] {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i] ?? "";
    const key = `l${i}`;
    if (isTableRow(line)) {
      const rows: string[][] = [];
      let header: string[] | null = null;
      while (i < lines.length && isTableRow(lines[i] ?? "")) {
        const l = lines[i] ?? "";
        if (isDivider(l)) {
          if (!header && rows.length) header = rows.pop() ?? null;
        } else rows.push(splitRow(l));
        i++;
      }
      out.push(
        <div key={key} className="md-table-wrap">
          <table className="md-table">
            {header && (
              <thead>
                <tr>{header.map((h, j) => <th key={j}>{cell(h, `${key}h${j}`)}</th>)}</tr>
              </thead>
            )}
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri}>{r.map((c, j) => <td key={j}>{cell(c, `${key}r${ri}c${j}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) out.push(<hr key={key} className="md-hr" />);
    else if (line.startsWith("### ")) out.push(<h4 key={key} className="md-h4">{inline(line.slice(4), key)}</h4>);
    else if (line.startsWith("## ")) out.push(<h3 key={key} className="md-h3">{inline(line.slice(3), key)}</h3>);
    else if (line.startsWith("# ")) out.push(<h3 key={key} className="md-h3">{inline(line.slice(2), key)}</h3>);
    else if (/^\s*[-*•] /.test(line)) out.push(<div key={key} className="md-li"><span aria-hidden="true">•</span><span>{inline(line.replace(/^\s*[-*•] /, ""), key)}</span></div>);
    else if (/^\s*\d+[.)] /.test(line)) {
      const [, num = "", rest = ""] = /^\s*(\d+)[.)] (.*)$/.exec(line) ?? [];
      out.push(<div key={key} className="md-li"><span aria-hidden="true">{num}.</span><span>{inline(rest, key)}</span></div>);
    } else if (!line.trim()) out.push(<div key={key} className="md-gap" />);
    else out.push(<p key={key} className="md-p">{inline(line.replace(BR, " "), key)}</p>);
    i++;
  }
  return out;
}

/** Wrapper that styles rendered markdown; tone="band" for text on the dark/blue band. */
export function Markdown({ text, tone = "page" }: { text: string; tone?: "page" | "band" }) {
  return <div className={`md ${tone === "band" ? "md-band" : ""}`}>{renderMarkdown(text)}</div>;
}
