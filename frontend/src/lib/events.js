// Create a new agent message with default state
export function newAgentMessage(id) {
  return {
    id,
    role: "agent",
    status: "running",

    plan: null,
    steps: [],
    pending: "",
    answer: "",
    citations: [],

    stats: null,
    error: "",

    maxSteps: 0,
    step: 0,
    model: "",
  };
}

// Apply server events to the agent message
// Returns a new message without mutating the original
export function applyEvent(message, event) {
  switch (event.type) {

    // Initialize investigation
    case "start":
      return {
        ...message,
        maxSteps: event.max_steps,
        model: `${event.provider} · ${event.model}`,
      };

    // Switch between LLM providers
    case "provider_switch":
      return {
        ...message,
        pending: "",
        model: event.model,
        steps: [
          ...message.steps,
          {
            kind: "switch",
            from: event.from,
            to: event.to,
            reason: event.reason,
            errKind: event.kind,
          },
        ],
      };

    // Store investigation plan
    case "plan":
      return {
        ...message,
        plan: {
          approach: event.approach,
          steps: event.steps,
        },
      };

    // Update current investigation step
    case "turn":
      return {
        ...message,
        step: event.step,
        pending: "",
      };

    // Append streaming response text
    case "delta":
      return {
        ...message,
        pending: message.pending + event.text,
      };

    // Record agent reasoning event
    case "thought":
      return {
        ...message,
        pending: "",
        steps: [
          ...message.steps,
          {
            kind: "thought",
            text: event.text,
          },
        ],
      };

    // Record tool execution start
    case "tool_call":
      return {
        ...message,
        pending: "",
        steps: [
          ...message.steps,
          {
            kind: "tool",
            id: event.id,
            name: event.name,
            args: event.args,
            status: "running",
          },
        ],
      };

    // Update tool execution result
    case "tool_result":
      return {
        ...message,
        steps: message.steps.map((step) =>
          step.kind === "tool" && step.id === event.id
            ? {
                ...step,
                status: event.ok ? "ok" : "fail",
                summary: event.summary,
                output: event.output,
                ms: event.ms,
                files: event.files,
              }
            : step
        ),
      };

    // Record rejected draft
    case "draft_rejected":
      return {
        ...message,
        pending: "",
        steps: [
          ...message.steps,
          {
            kind: "rejected",
            text: message.pending,
          },
        ],
      };

    // Record citation verification result
    case "critic":
      return {
        ...message,
        citations: event.citations,
        steps: [
          ...message.steps,
          {
            kind: "critic",
            ok: event.ok,
            issues: event.issues,
            citations: event.citations,
            revision: event.revision,
          },
        ],
      };

    // Store final answer
    case "answer":
      return {
        ...message,
        pending: "",
        answer: event.text,
        citations: event.citations,
      };

    // Complete investigation
    case "done":
      return {
        ...message,
        status: "done",
        stats: event.stats,
        pending: "",
        model: event.stats?.model || message.model,
      };

    // Handle investigation errors
    case "error":
      return {
        ...message,
        status: "error",
        error: event.message,
        pending: "",
      };

    // Ignore unknown events
    default:
      return message;
  }
}

// Collect all files accessed or referenced by agents
export function filesTouched(messages) {
  const touchedFiles = new Set();

  for (const message of messages) {
    if (message.role !== "agent") continue;

    // Collect files accessed through tool calls
    for (const step of message.steps || []) {
      if (step.kind !== "tool") continue;

      (step.files || []).forEach((file) => {
        touchedFiles.add(file.path);
      });
    }

    // Collect valid file citations
    (message.citations || []).forEach((citation) => {
      if (citation.status !== "invalid") {
        touchedFiles.add(citation.path);
      }
    });
  }

  return touchedFiles;
}

// Format milliseconds into a readable duration
export const fmtMs = (ms) => {
  return ms < 1000
    ? `${ms} ms`
    : `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
};
