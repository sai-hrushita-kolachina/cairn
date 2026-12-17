import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import {
  Check,
  Copy,
  ShieldAlert,
  ShieldCheck,
  CircleDashed,
} from "lucide-react";

import { highlightHtml } from "../../lib/highlight.js";
import {
  parseCitation,
  withCitationLinks,
} from "../../lib/citations.js";
import "./Markdown.css";

// Code block with syntax highlighting and copy functionality
function CodeBlock({ code, lang }) {
  const [copied, setCopied] = useState(false);

  // Copy code to clipboard
  const handleCopy = async () => {
    try {
      await navigator.clipboard?.writeText(code);

      setCopied(true);

      setTimeout(() => {
        setCopied(false);
      }, 1400);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="codeblock">

      {/* Code block toolbar */}
      <div className="codeblock-bar">
        <span>{lang || "text"}</span>

        <button
          className="ghost-btn"
          onClick={handleCopy}
          aria-label="Copy code"
        >
          {copied ? (
            <Check size={13} />
          ) : (
            <Copy size={13} />
          )}

          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      {/* Highlighted code content */}
      <pre>
        <code
          className="hljs"
          dangerouslySetInnerHTML={{
            __html: highlightHtml(code, lang),
          }}
        />
      </pre>
    </div>
  );
}

// Citation verification status configuration
const STATUS = {
  verified: {
    Icon: ShieldCheck,
    label: "Verified: this range exists and the agent read it",
  },

  invalid: {
    Icon: ShieldAlert,
    label: "This file or line range does not exist",
  },

  uninspected: {
    Icon: ShieldAlert,
    label: "The agent cited this without opening it",
  },

  pending: {
    Icon: CircleDashed,
    label: "Checking…",
  },
};

// Clickable source code citation
export function CitationChip({ citation, onOpen }) {
  const {
    Icon,
    label,
  } = STATUS[citation.status] || STATUS.pending;

  // Format citation line range
  const range =
    citation.start === citation.end
      ? citation.start
      : `${citation.start}-${citation.end}`;

  // Handle citation navigation
  const handleClick = () => {
    onOpen(
      citation.path,
      citation.start,
      citation.end
    );
  };

  return (
    <button
      className={`cite cite-${citation.status}`}
      title={`${citation.path}:${range} — ${label}`}
      onClick={handleClick}
    >
      <Icon size={12} />

      <span>
        {citation.path.split("/").pop()}:{range}
      </span>
    </button>
  );
}

// Allow only trusted URL protocols
const urlTransform = (url) => {
  return /^(https?:|mailto:|cairn:)/i.test(url)
    ? url
    : "";
};

// Main Markdown rendering component
export default function Markdown({
  text,
  citations = [],
  onOpen,
}) {
  // Map raw citation references to their metadata
  const byRaw = new Map(
    citations.map((citation) => [
      citation.raw,
      citation,
    ])
  );

  // Custom Markdown rendering components
  const components = {

    // Handle normal links and Cairn citations
    a({ href, children }) {
      if (href?.startsWith("cairn:")) {
        const raw = decodeURIComponent(href.slice(6));

        const citation =
          byRaw.get(raw) || parseCitation(raw);

        return citation ? (
          <CitationChip
            citation={citation}
            onOpen={onOpen}
          />
        ) : (
          <span>{children}</span>
        );
      }

      return (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
        >
          {children}
        </a>
      );
    },

    // Replace default Markdown code blocks
    pre({ children }) {
      const child = Array.isArray(children)
        ? children[0]
        : children;

      // Extract programming language
      const lang = /language-([\w-]+)/.exec(
        child?.props?.className || ""
      )?.[1];

      // Extract source code
      const code = String(
        child?.props?.children ?? ""
      ).replace(/\n$/, "");

      return (
        <CodeBlock
          code={code}
          lang={lang}
        />
      );
    },
  };

  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={components}
        urlTransform={urlTransform}
      >
        {withCitationLinks(text)}
      </ReactMarkdown>
    </div>
  );
}
