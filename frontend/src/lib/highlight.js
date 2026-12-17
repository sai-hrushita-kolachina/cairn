import hljs from "highlight.js/lib/common";

// Escape HTML characters to prevent HTML injection
const escapeHtml = (value) => {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
};

// Generate syntax-highlighted HTML
export function highlightHtml(code, lang) {
  try {
    // Highlight code when the language is supported
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, {
        language: lang,
        ignoreIllegals: true,
      }).value;
    }
  } catch {
    // Fall back to escaped plain text
  }

  return escapeHtml(code);
}

// Highlight code and split it into individually renderable lines
// Reopen spans that cross line breaks to maintain valid HTML
export function highlightLines(code, lang) {
  const html = highlightHtml(code, lang);

  // Track currently open HTML span tags
  const openTags = [];

  return html.split("\n").map((rawLine) => {
    // Restore tags opened in previous lines
    const line = openTags.join("") + rawLine;

    // Identify opening and closing span tags
    const tagPattern = /<span[^>]*>|<\/span>/g;

    let match;

    // Update the open tag stack
    while ((match = tagPattern.exec(rawLine))) {
      if (match[0] === "</span>") {
        openTags.pop();
      } else {
        openTags.push(match[0]);
      }
    }

    // Close remaining spans at the end of each line
    return line + "</span>".repeat(openTags.length);
  });
}
