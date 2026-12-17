import { useEffect, useRef, useState } from "react";
import {
  GitBranch,
  HardDrive,
  Loader2,
  Upload,
  X,
} from "lucide-react";

import { api } from "../../api.js";
import "./AddRepoDialog.css";

// Repository input modes
const MODES = [
  {
    id: "path",
    label: "Local folder",
    Icon: HardDrive,
    placeholder: "/Users/you/projects/my-app",
    help: "Absolute path on the machine running the Cairn backend. Files are read in place and never modified.",
  },
  {
    id: "git",
    label: "Git URL",
    Icon: GitBranch,
    placeholder: "https://github.com/owner/repo",
    help: "Cloned shallowly (latest commit only) into the backend's data folder.",
  },
  {
    id: "zip",
    label: "Zip file",
    Icon: Upload,
    placeholder: "",
    help: "Upload a project archive. It will be extracted into the backend's data folder.",
  },
];

export default function AddRepoDialog({
  onClose,
  onAdded,
  allowLocal,
}) {
  // State
  const [mode, setMode] = useState(allowLocal ? "path" : "git");
  const [value, setValue] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const inputRef = useRef(null);

  // Current mode configuration
  const currentMode = MODES.find(({ id }) => id === mode);

  // Focus input and handle Escape key
  useEffect(() => {
    inputRef.current?.focus();

    const handleEscape = (event) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    window.addEventListener("keydown", handleEscape);

    return () => {
      window.removeEventListener("keydown", handleEscape);
    };
  }, [mode, onClose]);

  // Submit repository
  const handleSubmit = async (event) => {
    event.preventDefault();

    if (!ready || busy) return;

    setBusy(true);
    setError("");

    try {
      const repo =
        mode === "zip"
          ? await api.uploadRepo(file)
          : await api.addRepo(mode, value.trim());

      onAdded(repo);
    } catch (err) {
      setError(err.message || "Failed to add repository.");
    } finally {
      setBusy(false);
    }
  };

  // Change repository mode
  const handleModeChange = (newMode) => {
    setMode(newMode);
    setError("");
  };

  // Handle file selection
  const handleFileChange = (event) => {
    setFile(event.target.files?.[0] || null);
    setError("");
  };

  // Form validation
  const ready =
    mode === "zip"
      ? Boolean(file)
      : value.trim().length > 0;

  return (
    <div
      className="scrim"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <form
        className="dialog"
        onSubmit={handleSubmit}
        role="dialog"
        aria-modal="true"
        aria-label="Add repository"
      >
        {/* Dialog Header */}
        <div className="dialog-head">
          <h2>Add a repository</h2>

          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close"
          >
            <X size={16} />
          </button>
        </div>

        {/* Repository Mode Selector */}
        <div className="seg" role="tablist">
          {MODES.filter(
            ({ id }) => id !== "path" || allowLocal
          ).map(({ id, label, Icon }) => (
            <button
              type="button"
              key={id}
              role="tab"
              aria-selected={mode === id}
              className={mode === id ? "on" : ""}
              onClick={() => handleModeChange(id)}
            >
              <Icon size={14} />
              {label}
            </button>
          ))}
        </div>

        {/* Repository Input */}
        {mode === "zip" ? (
          <label className="drop">
            <Upload size={18} />

            <span>
              {file ? file.name : "Choose a .zip file"}
            </span>

            <input
              ref={inputRef}
              type="file"
              accept=".zip"
              onChange={handleFileChange}
            />
          </label>
        ) : (
          <input
            ref={inputRef}
            className="text-input"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder={currentMode.placeholder}
            spellCheck={false}
            aria-label={currentMode.label}
          />
        )}

        {/* Mode Description */}
        <p className="help">{currentMode.help}</p>

        {/* Error Message */}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}

        {/* Dialog Actions */}
        <div className="dialog-actions">
          <button
            type="button"
            className="btn"
            onClick={onClose}
          >
            Cancel
          </button>

          <button
            type="submit"
            className="btn primary"
            disabled={!ready || busy}
          >
            {busy && (
              <Loader2 size={14} className="spin" />
            )}

            Add repository
          </button>
        </div>
      </form>
    </div>
  );
}