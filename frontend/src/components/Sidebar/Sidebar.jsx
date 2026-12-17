import { useMemo, useState } from "react";
import {
  AlertCircle,
  ChevronRight,
  FileCode2,
  Folder,
  GitBranch,
  HardDrive,
  Loader2,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";

import Logo from "../Logo/Logo.jsx";
import "./Sidebar.css";

// Repository source type icons
const KIND_ICON = {
  path: HardDrive,
  git: GitBranch,
  zip: Upload,
};

// Filter file tree based on search query
function pruneTree(nodes, query) {
  if (!query) return nodes;

  const filtered = [];

  for (const node of nodes) {
    if (node.type === "file") {
      if (node.path.toLowerCase().includes(query)) {
        filtered.push(node);
      }

      continue;
    }

    const children = pruneTree(node.children, query);

    if (children.length || node.name.toLowerCase().includes(query)) {
      filtered.push({
        ...node,
        children: children.length ? children : node.children,
      });
    }
  }

  return filtered;
}

// Individual file tree node
function TreeNode({
  node,
  depth,
  open,
  toggle,
  onOpen,
  active,
  touched,
  forceOpen,
}) {
  // File node
  if (node.type === "file") {
    const isActive = active === node.path;
    const isTouched = touched.has(node.path);

    return (
      <li>
        <button
          className={`tn file ${isActive ? "on" : ""}`}
          style={{
            paddingLeft: 10 + depth * 14,
          }}
          onClick={() => onOpen(node.path)}
          title={node.path}
        >
          <FileCode2 size={14} />

          <span className="tn-name">
            {node.name}
          </span>

          {isTouched && (
            <i
              className="seen"
              title="The agent looked at this file"
            />
          )}
        </button>
      </li>
    );
  }

  // Directory node
  const isOpen = forceOpen || open.has(node.path);

  return (
    <li>
      <button
        className="tn dir"
        style={{
          paddingLeft: 10 + depth * 14,
        }}
        onClick={() => toggle(node.path)}
        aria-expanded={isOpen}
      >
        <ChevronRight
          size={13}
          className={`chev ${isOpen ? "open" : ""}`}
        />

        <Folder size={14} />

        <span className="tn-name">
          {node.name}
        </span>
      </button>

      {/* Render directory children */}
      {isOpen && (
        <ul>
          {node.children.map((child) => (
            <TreeNode
              key={child.path}
              node={child}
              depth={depth + 1}
              open={open}
              toggle={toggle}
              onOpen={onOpen}
              active={active}
              touched={touched}
              forceOpen={forceOpen}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

// Repository list item
function RepositoryItem({
  repo,
  activeId,
  onSelect,
  onDelete,
}) {
  const Icon = KIND_ICON[repo.kind] || HardDrive;

  const isActive = repo.id === activeId;
  const isReady = repo.status === "ready";
  const hasError = repo.status === "error";

  // Repository status indicator
  const statusIcon = isReady ? null : hasError ? (
    <AlertCircle size={14} className="bad" />
  ) : (
    <Loader2 size={14} className="spin" />
  );

  // Repository status description
  const statusText = hasError
    ? repo.error
    : repo.status === "cloning"
      ? "Cloning…"
      : `Indexing… ${repo.files_indexed} files`;

  return (
    <li>
      <div className={`repo ${isActive ? "on" : ""}`}>
        <button
          className="repo-main"
          onClick={() => onSelect(repo.id)}
        >
          <Icon size={14} />

          <span className="repo-name">
            {repo.name}
          </span>

          {statusIcon}
        </button>

        <button
          className="icon-btn quiet"
          onClick={() => onDelete(repo)}
          aria-label={`Remove ${repo.name}`}
        >
          <Trash2 size={13} />
        </button>
      </div>

      {/* Show indexing or error status for active repository */}
      {!isReady && isActive && (
        <div className={`repo-status ${repo.status}`}>
          {statusText}
        </div>
      )}
    </li>
  );
}

// Repository section
function RepositorySection({
  repos,
  activeId,
  onSelect,
  onAdd,
  onDelete,
}) {
  return (
    <div className="side-section">

      {/* Section heading and add repository button */}
      <div className="side-title">
        <span>Repositories</span>

        <button
          className="icon-btn"
          onClick={onAdd}
          aria-label="Add repository"
        >
          <Plus size={16} />
        </button>
      </div>

      {/* Empty repository state */}
      {repos.length === 0 && (
        <p className="side-empty">
          Add a folder, git URL or zip to start asking questions.
        </p>
      )}

      {/* Repository list */}
      <ul className="repo-list">
        {repos.map((repo) => (
          <RepositoryItem
            key={repo.id}
            repo={repo}
            activeId={activeId}
            onSelect={onSelect}
            onDelete={onDelete}
          />
        ))}
      </ul>
    </div>
  );
}

// File search input
function FileFilter({ filter, setFilter }) {
  return (
    <label className="filter">
      <Search size={14} />

      <input
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
        placeholder="Filter files"
        aria-label="Filter files"
      />
    </label>
  );
}

// Repository file tree
function FileTree({
  nodes,
  open,
  toggle,
  onOpenFile,
  activePath,
  touched,
  forceOpen,
}) {
  return (
    <ul className="tree">
      {nodes.map((node) => (
        <TreeNode
          key={node.path}
          node={node}
          depth={0}
          open={open}
          toggle={toggle}
          onOpen={onOpenFile}
          active={activePath}
          touched={touched}
          forceOpen={forceOpen}
        />
      ))}

      {/* Empty search results */}
      {nodes.length === 0 && (
        <li className="side-empty">
          No files match.
        </li>
      )}
    </ul>
  );
}

// File explorer section
function FileExplorer({
  tree,
  activePath,
  onOpenFile,
  touched,
}) {
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState(() => new Set());

  // Normalize search query
  const query = filter.trim().toLowerCase();

  // Filter repository tree
  const nodes = useMemo(
    () => pruneTree(tree?.children || [], query),
    [tree, query]
  );

  // Toggle directory expansion
  const handleToggle = (path) => {
    setOpen((previous) => {
      const next = new Set(previous);

      if (next.has(path)) {
        next.delete(path);
      } else {
        next.add(path);
      }

      return next;
    });
  };

  return (
    <div className="side-section tree-wrap">

      {/* File search */}
      <FileFilter
        filter={filter}
        setFilter={setFilter}
      />

      {/* File and directory hierarchy */}
      <FileTree
        nodes={nodes}
        open={open}
        toggle={handleToggle}
        onOpenFile={onOpenFile}
        activePath={activePath}
        touched={touched}
        forceOpen={Boolean(query)}
      />
    </div>
  );
}

// Main sidebar component
export default function Sidebar({
  repos,
  activeId,
  onSelect,
  onAdd,
  onDelete,
  tree,
  activePath,
  onOpenFile,
  touched,
}) {
  return (
    <aside className="sidebar">

      {/* CAIRN branding */}
      <div className="brand">
        <Logo size={27} />
        <span>CAIRN</span>
      </div>

      {/* Repository management */}
      <RepositorySection
        repos={repos}
        activeId={activeId}
        onSelect={onSelect}
        onAdd={onAdd}
        onDelete={onDelete}
      />

      {/* File explorer */}
      {tree && (
        <FileExplorer
          tree={tree}
          activePath={activePath}
          onOpenFile={onOpenFile}
          touched={touched}
        />
      )}
    </aside>
  );
}
