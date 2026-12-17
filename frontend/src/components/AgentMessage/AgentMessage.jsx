import { useEffect, useState } from "react";
import {
  Check,
  ChevronRight,
  Copy,
  Crosshair,
  FileText,
  FlaskConical,
  FolderTree,
  ListTree,
  Loader2,
  Network,
  Repeat2,
  Search,
  ShieldAlert,
  ShieldCheck,
  Split,
  X,
  Link2,
  TriangleAlert,
} from "lucide-react";

import Markdown from "../Markdown/Markdown.jsx";
import { fmtMs } from "../../lib/events.js";
import "./AgentMessage.css";

// Tool metadata and display configuration
const TOOLS = {
  search_code: {
    Icon: Search,
    label: "Searched code",
    arg: (args) => args.query,
  },

  find_symbol: {
    Icon: Crosshair,
    label: "Looked up symbol",
    arg: (args) => args.name,
  },

  find_references: {
    Icon: Link2,
    label: "Found usages of",
    arg: (args) => args.symbol,
  },

  read_file: {
    Icon: FileText,
    label: "Read",
    arg: (args) => args.path,
    range: (args) =>
      args.start_line
        ? `${args.start_line}${args.end_line ? `-${args.end_line}` : ""}`
        : "",
  },

  list_dir: {
    Icon: FolderTree,
    label: "Listed",
    arg: (args) => args.path || ".",
  },

  file_outline: {
    Icon: ListTree,
    label: "Outlined",
    arg: (args) => args.path,
  },

  get_call_graph: {
    Icon: Network,
    label: "Traced calls of",
    arg: (args) => args.symbol,
  },

  get_imports: {
    Icon: Split,
    label: "Checked imports of",
    arg: (args) => args.path,
  },

  verify_patch: {
    Icon: FlaskConical,
    label: "Verified patch",
    arg: () => "",
  },
};

// Investigation progress indicator
function Budget({ used, max, running }) {
  if (!max) return null;

  return (
    <div
      className="budget"
      role="img"
      aria-label={`Step ${used} of ${max}`}
    >
      {Array.from({ length: max }, (_, index) => (
        <i
          key={index}
          className={
            index < used
              ? running && index === used - 1
                ? "on live"
                : "on"
              : ""
          }
        />
      ))}
    </div>
  );
}

// Individual tool execution row
function ToolRow({ step, onOpen }) {
  const [open, setOpen] = useState(false);

  const meta = TOOLS[step.name] || {
    Icon: Search,
    label: step.name,
    arg: () => "",
  };

  const Icon = meta.Icon;
  const args = step.args || {};

  const argument = meta.arg(args);
  const range = meta.range?.(args);

  const canOpen = step.name === "read_file" && args.path;

  // Handle file path navigation
  const handleFileOpen = (event) => {
    if (!canOpen) return;

    event.stopPropagation();

    onOpen(args.path, args.start_line, args.end_line);
  };

  // Toggle tool output
  const handleToggle = () => {
    if (step.output) {
      setOpen((previous) => !previous);
    }
  };

  // Determine tool execution status icon
  const statusIcon =
    step.status === "running" ? (
      <Loader2 size={13} className="spin" />
    ) : step.status === "fail" ? (
      <X size={13} />
    ) : (
      <Icon size={13} />
    );

  return (
    <li className={`node tool ${step.status}`}>
      <span className="dot">{statusIcon}</span>

      <div className="node-body">
        <button
          className="tool-head"
          onClick={handleToggle}
          aria-expanded={open}
        >
          <span className="tool-label">{meta.label}</span>

          {argument && (
            <code
              className={`arg ${canOpen ? "link" : ""}`}
              onClick={handleFileOpen}
            >
              {argument}
              {range ? `:${range}` : ""}
            </code>
          )}

          <span className="grow" />

          {step.ms != null && (
            <span className="ms">{fmtMs(step.ms)}</span>
          )}

          {step.output && (
            <ChevronRight
              size={14}
              className={`chev ${open ? "open" : ""}`}
            />
          )}
        </button>

        {step.summary && (
          <div className="tool-summary">{step.summary}</div>
        )}

        {open && (
          <pre className="tool-out">{step.output}</pre>
        )}
      </div>
    </li>
  );
}

// Investigation timeline and execution history
function Trace({ msg, onOpen }) {
  const running = msg.status === "running";

  const [open, setOpen] = useState(true);

  // Automatically collapse completed investigations
  useEffect(() => {
    if (!running) {
      setOpen(false);
    }
  }, [running]);

  // Calculate total tool calls
  const toolCalls = msg.steps.filter(
    (step) => step.kind === "tool"
  ).length;

  // Generate investigation status title
  const title = running
    ? msg.step
      ? `Investigating · step ${msg.step} of ${msg.maxSteps}`
      : "Starting up"
    : msg.status === "error"
      ? "Stopped with an error"
      : msg.status === "stopped"
        ? "Stopped"
        : `Investigated in ${fmtMs(msg.stats?.ms || 0)} · ${toolCalls} tool call${toolCalls === 1 ? "" : "s"}${msg.stats?.model ? ` · ${msg.stats.model}` : ""}`;

  // Toggle investigation details
  const handleToggle = () => {
    setOpen((previous) => !previous);
  };

  return (
    <section
      className="trace"
      aria-label="Agent investigation"
    >
      <button
        className="trace-head"
        onClick={handleToggle}
        aria-expanded={open}
      >
        <ChevronRight
          size={15}
          className={`chev ${open ? "open" : ""}`}
        />

        <span className="trace-title">{title}</span>

        <Budget
          used={msg.step}
          max={msg.maxSteps}
          running={running}
        />
      </button>

      {open && (
        <ol className="ledger">

          {/* Investigation plan */}
          {msg.plan && (
            <li className="node plan">
              <span className="dot">
                <ListTree size={13} />
              </span>

              <div className="node-body">
                <div className="plan-approach">
                  {msg.plan.approach}
                </div>

                <ol className="plan-steps">
                  {msg.plan.steps.map((step, index) => (
                    <li key={index}>{step}</li>
                  ))}
                </ol>
              </div>
            </li>
          )}

          {/* Investigation execution steps */}
          {msg.steps.map((step, index) => {

            {/* Tool execution */}
            if (step.kind === "tool") {
              return (
                <ToolRow
                  key={step.id + index}
                  step={step}
                  onOpen={onOpen}
                />
              );
            }

            {/* Agent reasoning event */}
            if (step.kind === "thought") {
              return (
                <li
                  key={index}
                  className="node thought"
                >
                  <span className="dot small" />

                  <div className="node-body">
                    {step.text}
                  </div>
                </li>
              );
            }

            {/* Tool provider fallback */}
            if (step.kind === "switch") {
              return (
                <li
                  key={index}
                  className="node switch"
                >
                  <span className="dot">
                    <Repeat2 size={13} />
                  </span>

                  <div className="node-body">
                    <strong>
                      {step.from} unavailable, switched to {step.to}.
                    </strong>

                    <div className="muted">
                      {step.reason}
                    </div>
                  </div>
                </li>
              );
            }

            {/* Rejected draft event */}
            if (step.kind === "rejected") {
              return (
                <li
                  key={index}
                  className="node rejected"
                >
                  <span className="dot">
                    <X size={13} />
                  </span>

                  <div className="node-body">
                    <strong>Draft discarded.</strong>{" "}
                    The critic found citations it could not verify.
                  </div>
                </li>
              );
            }

            {/* Citation verification event */}
            const failedCitations = step.citations.filter(
              (citation) => citation.status !== "verified"
            ).length;

            return (
              <li
                key={index}
                className={`node critic ${step.ok ? "ok" : "bad"}`}
              >
                <span className="dot">
                  {step.ok ? (
                    <ShieldCheck size={13} />
                  ) : (
                    <ShieldAlert size={13} />
                  )}
                </span>

                <div className="node-body">
                  <strong>
                    {step.citations.length === 0
                      ? "No citations to check."
                      : step.ok
                        ? `All ${step.citations.length} citation${step.citations.length === 1 ? "" : "s"} verified.`
                        : `${failedCitations} of ${step.citations.length} citations failed.`}
                  </strong>

                  {step.issues.length > 0 && (
                    <ul>
                      {step.issues.map((issue, issueIndex) => (
                        <li key={issueIndex}>{issue}</li>
                      ))}
                    </ul>
                  )}

                  {!step.ok && step.revision > 0 && (
                    <div className="muted">
                      Asked the model to revise (attempt {step.revision}).
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

// Files consulted during investigation
function Evidence({ msg, onOpen }) {
  const files = new Map();

  // Collect files from all tool execution steps
  for (const step of msg.steps) {
    if (step.kind !== "tool") continue;

    for (const file of step.files || []) {
      files.set(
        file.path,
        (files.get(file.path) || 0) + 1
      );
    }
  }

  if (files.size === 0) return null;

  return (
    <details className="evidence">
      <summary>
        {files.size} file{files.size === 1 ? "" : "s"} consulted
      </summary>

      <div className="evidence-list">
        {[...files.keys()].map((path) => (
          <button
            key={path}
            className="file-chip"
            onClick={() => onOpen(path)}
            title={path}
          >
            <FileText size={12} />
            {path}
          </button>
        ))}
      </div>
    </details>
  );
}

// Main agent message component
export default function AgentMessage({ msg, onOpen }) {
  const [copied, setCopied] = useState(false);

  const live =
    msg.status === "running" && msg.pending;

  // Copy final answer to clipboard
  const handleCopy = async () => {
    try {
      await navigator.clipboard?.writeText(msg.answer);
      setCopied(true);

      setTimeout(() => {
        setCopied(false);
      }, 1400);
    } catch {
      setCopied(false);
    }
  };

  return (
    <article className="agent-msg">

      {/* Investigation timeline */}
      <Trace msg={msg} onOpen={onOpen} />

      {/* Streaming response */}
      {live && (
        <div className="answer streaming">
          <Markdown
            text={msg.pending}
            citations={[]}
            onOpen={onOpen}
          />

          <span className="caret" />
        </div>
      )}

      {/* Final response */}
      {msg.answer && (
        <div className="answer">
          <Markdown
            text={msg.answer}
            citations={msg.citations}
            onOpen={onOpen}
          />

          <div className="answer-foot">

            {/* Referenced files */}
            <Evidence msg={msg} onOpen={onOpen} />

            {/* Copy answer action */}
            <button
              className="ghost-btn"
              onClick={handleCopy}
            >
              {copied ? (
                <Check size={13} />
              ) : (
                <Copy size={13} />
              )}

              {copied ? "Copied" : "Copy answer"}
            </button>
          </div>
        </div>
      )}

      {/* Error notification */}
      {msg.status === "error" && (
        <div
          className="notice error"
          role="alert"
        >
          <TriangleAlert size={16} />

          <div>{msg.error}</div>
        </div>
      )}
    </article>
  );
}
