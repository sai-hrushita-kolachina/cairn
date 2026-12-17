import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Menu,
  MessageSquarePlus,
  Square,
  TriangleAlert,
  Loader2,
} from "lucide-react";

import AgentMessage from "../AgentMessage/AgentMessage.jsx";
import "./Chat.css";

// Suggested questions for repository exploration
const SUGGESTIONS = [
  "Give me a tour of the architecture: the main modules and how they connect.",
  "Where does execution start, and what happens next?",
  "How are configuration and error handling done here?",
  "Which file is imported by the most others, and what would break if I changed it?",
];

// Language visualization colors
const LANG_COLORS = [
  "#eeeeee",
  "#bdbdbd",
  "#858585",
  "#555555",
  "#3d3d3d",
  "#292929",
];

// Repository introduction and overview
function RepoIntro({ repo, onSend, disabled }) {
  const stats = repo.stats;

  // Calculate total lines across all languages
  const totalLines =
    stats?.languages?.reduce(
      (total, language) => total + language.lines,
      0
    ) || 1;

  return (
    <div className="intro">
      <h1>Ask {repo.name} a question</h1>

      <p className="intro-sub">
        Cairn reads the code the way you would: it searches,
        opens files, follows calls and imports, then answers
        with citations it has checked against the source.
      </p>

      {/* Repository statistics and language distribution */}
      {stats && (
        <div className="langs" aria-label="Languages">

          {/* Language distribution bar */}
          <div className="langbar">
            {stats.languages.map((language, index) => (
              <i
                key={language.name}
                style={{
                  width: `${(language.lines / totalLines) * 100}%`,
                  background:
                    LANG_COLORS[index % LANG_COLORS.length],
                }}
                title={`${language.name}: ${language.lines} lines`}
              />
            ))}
          </div>

          {/* Language legend and repository statistics */}
          <div className="langkey">
            {stats.languages.slice(0, 4).map((language, index) => (
              <span key={language.name}>
                <i
                  style={{
                    background: LANG_COLORS[index],
                  }}
                />
                {language.name}
              </span>
            ))}

            <span className="grow" />

            <span>
              {stats.files.toLocaleString()} files ·{" "}
              {stats.lines.toLocaleString()} lines ·{" "}
              {stats.symbols.toLocaleString()} symbols ·{" "}
              {stats.retrieval}
            </span>
          </div>
        </div>
      )}

      {/* Suggested repository questions */}
      <ul className="suggest">
        {SUGGESTIONS.map((question) => (
          <li key={question}>
            <button
              onClick={() => onSend(question)}
              disabled={disabled}
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

// API connection and provider configuration alerts
function ChatAlerts({ apiDown, health, llmOk }) {
  return (
    <>
      {/* Backend connection error */}
      {apiDown && (
        <div
          className="notice error banner"
          role="alert"
        >
          <TriangleAlert size={16} />

          <div>
            Can’t reach the Cairn API. Start it with{" "}
            <code>uvicorn app.main:app --port 8000</code>{" "}
            from the <code>backend</code> folder.
          </div>
        </div>
      )}

      {/* LLM provider configuration warning */}
      {!apiDown && health && !llmOk && (
        <div
          className="notice warn banner"
          role="alert"
        >
          <TriangleAlert size={16} />

          <div>
            No provider has an API key. Add keys to{" "}
            <code>backend/.env</code> and set{" "}
            <code>PROVIDER_ORDER</code> (for example{" "}
            <code>gemini,openai,groq</code>), or use{" "}
            <code>PROVIDER_ORDER=demo</code> to try the
            interface without a model.
          </div>
        </div>
      )}
    </>
  );
}

// Chat header and repository controls
function ChatHeader({ repo, ready, messages, running, onMenu, onClear }) {
  return (
    <header className="chat-head">
      <button
        className="icon-btn menu-btn"
        onClick={onMenu}
        aria-label="Open sidebar"
      >
        <Menu size={18} />
      </button>

      <div className="chat-title">
        <strong>
          {repo ? repo.name : "No repository"}
        </strong>

        {repo && !ready && (
          <span className="chip warn">
            <Loader2 size={12} className="spin" />
            {repo.status}
          </span>
        )}
      </div>

      <span className="grow" />

      {messages.length > 0 && (
        <button
          className="btn quiet"
          onClick={onClear}
          disabled={running}
        >
          <MessageSquarePlus size={14} />
          New chat
        </button>
      )}
    </header>
  );
}

// Individual message rendering
function MessageList({ repo, messages, canSend, onSend, onOpen }) {
  return (
    <div className="thread">

      {/* Empty repository state */}
      {!repo && (
        <div className="intro">
          <h1>Add a repository to begin</h1>

          <p className="intro-sub">
            Use the + beside Repositories to point Cairn at a
            folder, a git URL or a zip file.
          </p>
        </div>
      )}

      {/* Initial repository introduction */}
      {repo && messages.length === 0 && (
        <RepoIntro
          repo={repo}
          onSend={(question) => canSend && onSend(question)}
          disabled={!canSend}
        />
      )}

      {/* Conversation messages */}
      {messages.map((message) =>
        message.role === "user" ? (
          <div
            key={message.id}
            className="user-msg"
          >
            <div>{message.text}</div>
          </div>
        ) : (
          <AgentMessage
            key={message.id}
            msg={message}
            onOpen={onOpen}
          />
        )
      )}
    </div>
  );
}

// Chat input and message submission
function ChatComposer({
  ready,
  running,
  text,
  setText,
  onSubmit,
  onStop,
  textareaRef,
  repo,
  canSend,
}) {
  // Handle keyboard shortcuts
  const handleKeyDown = (event) => {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      onSubmit();
    }
  };

  return (
    <div className="composer-wrap">
      <div className="composer">
        <textarea
          ref={textareaRef}
          rows={1}
          value={text}
          placeholder={
            ready
              ? `Ask about ${repo.name}…`
              : "Waiting for the repository to finish indexing…"
          }
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!ready}
          aria-label="Question"
        />

        {/* Stop generation or send message */}
        {running ? (
          <button
            className="send stop"
            onClick={onStop}
            aria-label="Stop"
          >
            <Square size={14} fill="currentColor" />
          </button>
        ) : (
          <button
            className="send"
            onClick={onSubmit}
            disabled={!text.trim() || !canSend}
            aria-label="Send"
          >
            <ArrowUp size={17} />
          </button>
        )}
      </div>
    </div>
  );
}

// Main chat component
export default function Chat({
  repo,
  messages,
  health,
  apiDown,
  running,
  onSend,
  onStop,
  onOpen,
  onClear,
  onMenu,
}) {
  // Chat input state
  const [text, setText] = useState("");

  // DOM references
  const scroller = useRef(null);
  const stick = useRef(true);
  const box = useRef(null);

  // Repository and provider readiness
  const ready = repo?.status === "ready";
  const llmOk = health?.llm_configured !== false;
  const canSend = ready && llmOk && !apiDown;

  // Automatically scroll when new messages arrive
  useEffect(() => {
    const element = scroller.current;

    if (element && stick.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [messages]);

  // Reset scroll position behavior when repository changes
  useEffect(() => {
    stick.current = true;
  }, [repo?.id]);

  // Automatically adjust textarea height
  useEffect(() => {
    const element = box.current;

    if (element) {
      element.style.height = "auto";
      element.style.height =
        Math.min(element.scrollHeight, 180) + "px";
    }
  }, [text]);

  // Handle chat submission
  const handleSubmit = () => {
    const question = text.trim();

    if (!question || running || !canSend) return;

    setText("");
    stick.current = true;

    onSend(question);
  };

  // Track whether the user is near the bottom of the chat
  const handleScroll = (event) => {
    const element = event.currentTarget;

    stick.current =
      element.scrollHeight -
        element.scrollTop -
        element.clientHeight <
      140;
  };

  return (
    <main className="chat">

      {/* Chat header */}
      <ChatHeader
        repo={repo}
        ready={ready}
        messages={messages}
        running={running}
        onMenu={onMenu}
        onClear={onClear}
      />

      {/* Backend and provider alerts */}
      <ChatAlerts
        apiDown={apiDown}
        health={health}
        llmOk={llmOk}
      />

      {/* Scrollable conversation area */}
      <div
        className="scroll"
        ref={scroller}
        onScroll={handleScroll}
      >
        <MessageList
          repo={repo}
          messages={messages}
          canSend={canSend}
          onSend={onSend}
          onOpen={onOpen}
        />
      </div>

      {/* Message composer */}
      <ChatComposer
        ready={ready}
        running={running}
        text={text}
        setText={setText}
        onSubmit={handleSubmit}
        onStop={onStop}
        textareaRef={box}
        repo={repo}
        canSend={canSend}
      />
    </main>
  );
}
