function esc(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function inline(raw: string): string {
  const codes: string[] = [];
  const parked = raw.replace(/`([^`]+)`/g, (_match, code: string) => {
    codes.push(esc(code));
    return `\u0000C${codes.length - 1}\u0000`;
  });
  let text = esc(parked);
  text = text.replace(/\u0000C(\d+)\u0000/g, (_match, index: string) => `<code>${codes[Number(index)]}</code>`);
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/(^|[\s(])\*([^*]+)\*/g, "$1<em>$2</em>");
  text = text.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_match, label: string, href: string) => {
    if (!/^(https?:|\/|#)/.test(href)) return label;
    return `<a href="${esc(href)}" target="_blank" rel="noreferrer">${label}</a>`;
  });
  return text;
}

function isBlockStart(line: string): boolean {
  return (
    /^```/.test(line) ||
    /^(#{1,4})\s+/.test(line) ||
    /^[-*]\s+/.test(line) ||
    /^\d+\.\s+/.test(line) ||
    /^>\s?/.test(line) ||
    /^\|.+\|$/.test(line.trim()) ||
    /^---+$/.test(line.trim())
  );
}

function renderTable(lines: string[]): string {
  const rows = lines.map((line) =>
    line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim()),
  );
  const hasSep = rows.length > 1 && rows[1].every((cell) => /^:?-{3,}:?$/.test(cell));
  const header = rows[0] ?? [];
  const body = hasSep ? rows.slice(2) : rows.slice(1);
  const head = `<thead><tr>${header.map((cell) => `<th>${inline(cell)}</th>`).join("")}</tr></thead>`;
  const bodyHtml = body
    .map((row) => `<tr>${row.map((cell) => `<td>${inline(cell)}</td>`).join("")}</tr>`)
    .join("");
  return `<div class="table-wrap"><table>${head}<tbody>${bodyHtml}</tbody></table></div>`;
}

export function renderMarkdown(markdown: string): string {
  const lines = markdown.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
  const html: string[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index] ?? "";
    if (!line.trim()) {
      index += 1;
      continue;
    }
    if (/^```/.test(line)) {
      const buffer: string[] = [];
      index += 1;
      while (index < lines.length && !/^```/.test(lines[index] ?? "")) {
        buffer.push(lines[index] ?? "");
        index += 1;
      }
      index += 1;
      html.push(`<pre><code>${esc(buffer.join("\n"))}</code></pre>`);
      continue;
    }
    if (/^\|.+\|$/.test(line.trim())) {
      const table: string[] = [];
      while (index < lines.length && /^\|.+\|$/.test((lines[index] ?? "").trim())) {
        table.push((lines[index] ?? "").trim());
        index += 1;
      }
      html.push(renderTable(table));
      continue;
    }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      const level = heading[1].length;
      html.push(`<h${level}>${inline(heading[2])}</h${level}>`);
      index += 1;
      continue;
    }
    if (/^---+$/.test(line.trim())) {
      html.push("<hr />");
      index += 1;
      continue;
    }
    if (/^>\s?/.test(line)) {
      const buffer: string[] = [];
      while (index < lines.length && /^>\s?/.test(lines[index] ?? "")) {
        buffer.push((lines[index] ?? "").replace(/^>\s?/, ""));
        index += 1;
      }
      html.push(`<blockquote><p>${inline(buffer.join(" "))}</p></blockquote>`);
      continue;
    }
    if (/^[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (index < lines.length && /^[-*]\s+/.test(lines[index] ?? "")) {
        items.push(`<li>${inline((lines[index] ?? "").replace(/^[-*]\s+/, ""))}</li>`);
        index += 1;
      }
      html.push(`<ul>${items.join("")}</ul>`);
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (index < lines.length && /^\d+\.\s+/.test(lines[index] ?? "")) {
        items.push(`<li>${inline((lines[index] ?? "").replace(/^\d+\.\s+/, ""))}</li>`);
        index += 1;
      }
      html.push(`<ol>${items.join("")}</ol>`);
      continue;
    }
    const paragraph = [line];
    index += 1;
    while (index < lines.length && (lines[index] ?? "").trim() && !isBlockStart(lines[index] ?? "")) {
      paragraph.push(lines[index] ?? "");
      index += 1;
    }
    html.push(`<p>${inline(paragraph.join(" "))}</p>`);
  }
  return html.join("\n");
}
