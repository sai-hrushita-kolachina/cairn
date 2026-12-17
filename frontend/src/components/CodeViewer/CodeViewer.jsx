import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Copy,
  ListTree,
  Loader2,
  X,
} from "lucide-react";

import { api } from "../../api.js";
import { highlightLines } from "../../lib/highlight.js";
import "./CodeViewer.css";

// Extract filename from file path
const getBaseName = (path) => path.split("/").pop();

// File tab navigation
function FileTabs({ tabs, active, onSelect, onClose }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((path) => {
        const filename = getBaseName(path);
        const isActive = path === active;

        return (
          <div
            key={path}
            role="tab"
            aria-selected={isActive}
            className={`tab ${isActive ? "on" : ""}`}
            title={path}
          >
            <button
              className="tab-name"
              onClick={() => onSelect(path)}
            >
              {filename}
            </button>

            <button
              className="tab-close"
              onClick={() => onClose(path)}
              aria-label={`Close ${filename}`}
            >
              <X size={12} />
            </button>
          </div>
        );
      })}
    </div>
  );
}

// File information and toolbar
function ViewerToolbar({
  active,
  data,
  outline,
  copied,
  onToggleOutline,
  onCopyPath,
}) {
  return (
    <div className="viewer-bar">
      <span className="crumbs" title={active}>
        {active}
      </span>

      {data && (
        <span className="meta">
          {data.language} · {data.total_lines} lines
        </span>
      )}

      {data?.outline?.length > 0 && (
        <button
          className="ghost-btn dark"
          onClick={onToggleOutline}
          aria-expanded={outline}
        >
          <ListTree size={13} />
          Symbols {data.outline.length}
        </button>
      )}

      <button
        className="ghost-btn dark"
        onClick={onCopyPath}
        aria-label="Copy path"
      >
        {copied ? (
          <Check size={13} />
        ) : (
          <Copy size={13} />
        )}
      </button>
    </div>
  );
}

// File symbol outline navigation
function FileOutline({ active, outline, onJump }) {
  if (!outline?.length) return null;

  return (
    <ul className="outline">
      {outline.map((symbol, index) => (
        <li key={index}>
          <button
            onClick={() => onJump(active, symbol.start, symbol.end)}
          >
            <span className="kind">{symbol.kind}</span>

            {symbol.name}

            <span className="ln">{symbol.start}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// Code loading and error states
function ViewerStatus({ entry }) {
  if (entry?.status === "loading") {
    return (
      <div className="viewer-msg">
        <Loader2 size={16} className="spin" />
        Loading…
      </div>
    );
  }

  if (entry?.status === "error") {
    return (
      <div className="viewer-msg err">
        {entry.error}
      </div>
    );
  }

  return null;
}

// Render highlighted source code
function CodeLines({ data, lines, range }) {
  return (
    <pre>
      {lines.map((html, index) => {
        const lineNumber = index + 1;

        const isHighlighted =
          range &&
          lineNumber >= range.start &&
          lineNumber <= (range.end || range.start);

        const isFirstLine =
          isHighlighted && lineNumber === range.start;

        return (
          <div
            key={lineNumber}
            data-line={lineNumber}
            className={`line ${isHighlighted ? "hit" : ""} ${isFirstLine ? "first" : ""}`}
          >
            <span className="gutter">
              {lineNumber}
            </span>

            <code
              className="hljs"
              dangerouslySetInnerHTML={{
                __html: html || " ",
              }}
            />
          </div>
        );
      })}

      {data.truncated && (
        <div className="viewer-msg">
          File truncated at 6,000 lines.
        </div>
      )}
    </pre>
  );
}

// Main code content viewer
function CodeContent({ entry, data, lines, range, bodyRef }) {
  return (
    <div className="code" ref={bodyRef}>
      <ViewerStatus entry={entry} />

      {data && (
        <CodeLines
          data={data}
          lines={lines}
          range={range}
        />
      )}
    </div>
  );
}

// Empty code viewer state
function EmptyViewer() {
  return (
    <aside className="viewer empty">
      <div className="viewer-empty">
        <p className="viewer-empty-title">
          No file open
        </p>

        <p>
          Pick a file in the tree, or click a citation in an
          answer to jump to the exact lines.
        </p>
      </div>
    </aside>
  );
}

// Main code viewer component
export default function CodeViewer({
  repoId,
  tabs,
  active,
  focus,
  onSelect,
  onClose,
  onJump,
}) {
  // File data and UI state
  const [files, setFiles] = useState({});
  const [outline, setOutline] = useState(false);
  const [copied, setCopied] = useState(false);

  // DOM reference
  const bodyRef = useRef(null);

  // Load selected file when it is not cached
  useEffect(() => {
    if (!active || files[active]) return;

    setFiles((previous) => ({
      ...previous,
      [active]: { status: "loading" },
    }));

    api
      .file(repoId, active)
      .then((data) => {
        setFiles((previous) => ({
          ...previous,
          [active]: {
            status: "ok",
            data,
          },
        }));
      })
      .catch((error) => {
        setFiles((previous) => ({
          ...previous,
          [active]: {
            status: "error",
            error: error.message,
          },
        }));
      });

  }, [active, repoId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Get selected file information
  const entry = active ? files[active] : null;

  const data =
    entry?.status === "ok" ? entry.data : null;

  // Generate syntax-highlighted code lines
  const lines = useMemo(() => {
    return data
      ? highlightLines(data.content, data.language)
      : [];
  }, [data]);

  // Get line focus information for the active file
  const range =
    focus && focus.path === active ? focus : null;

  // Automatically scroll to the focused line
  useEffect(() => {
    if (!data || !range || !bodyRef.current) return;

    const element = bodyRef.current.querySelector(
      `[data-line="${range.start}"]`
    );

    element?.scrollIntoView({
      block: "center",
      behavior: "smooth",
    });

  }, [data, range?.nonce]); // eslint-disable-line react-hooks/exhaustive-deps

  // Reset outline when switching files
  useEffect(() => {
    setOutline(false);
  }, [active]);

  // Handle copying the active file path
  const handleCopyPath = async () => {
    try {
      await navigator.clipboard?.writeText(active);
      setCopied(true);

      setTimeout(() => {
        setCopied(false);
      }, 1200);
    } catch {
      setCopied(false);
    }
  };

  // Toggle symbol outline
  const handleToggleOutline = () => {
    setOutline((previous) => !previous);
  };

  // Handle symbol selection
  const handleJump = (path, start, end) => {
    onJump(path, start, end);
    setOutline(false);
  };

  // Render empty state when no tabs are open
  if (tabs.length === 0) {
    return <EmptyViewer />;
  }

  return (
    <aside className="viewer">

      {/* File tabs */}
      <FileTabs
        tabs={tabs}
        active={active}
        onSelect={onSelect}
        onClose={onClose}
      />

      {/* Active file toolbar */}
      {active && (
        <ViewerToolbar
          active={active}
          data={data}
          outline={outline}
          copied={copied}
          onToggleOutline={handleToggleOutline}
          onCopyPath={handleCopyPath}
        />
      )}

      {/* Symbol outline */}
      {outline && data && (
        <FileOutline
          active={active}
          outline={data.outline}
          onJump={handleJump}
        />
      )}

      {/* Source code content */}
      <CodeContent
        entry={entry}
        data={data}
        lines={lines}
        range={range}
        bodyRef={bodyRef}
      />
    </aside>
  );
}
