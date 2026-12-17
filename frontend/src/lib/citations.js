// Citation pattern: [[file/path.js:10-20]]
export const CITE_RX =
  /\[\[\s*([^[\]:]+?)\s*:\s*(\d+)(?:\s*-\s*(\d+))?\s*\]\]/g;

// Encode citation references for safe URL usage
const encodeCitation = (value) =>
  encodeURIComponent(value).replace(
    /[()]/g,
    (character) =>
      "%" + character.charCodeAt(0).toString(16)
  );

// Convert citations into Markdown links
export function withCitationLinks(text) {
  return text.replace(
    CITE_RX,
    (raw, path, start, end) => {
      const filename = path.split("/").pop();

      const range = end
        ? `${start}-${end}`
        : start;

      return `[${filename}:${range}](cairn:${encodeCitation(raw)})`;
    }
  );
}

// Parse raw citation into structured metadata
export function parseCitation(raw) {
  const match = new RegExp(CITE_RX.source).exec(raw);

  if (!match) return null;

  const start = Number(match[2]);
  const end = Number(match[3] || match[2]);

  return {
    raw,
    path: match[1].trim(),
    start,
    end,
    status: "pending",
  };
}
