import {
  useCallback,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from 'react';

import { api, streamChat } from '../api.js';
import { applyEvent, filesTouched, newAgentMessage } from '../lib/events.js';

import Sidebar from '../components/Sidebar/Sidebar.jsx';
import Chat from '../components/Chat/Chat.jsx';
import CodeViewer from '../components/CodeViewer/CodeViewer.jsx';
import AddRepoDialog from '../components/AddRepoDialog/AddRepoDialog.jsx';

import { useAuth } from '../context/AuthContext.jsx';
import { LogOut } from 'lucide-react';

import './dashboard.css';

const STORE_KEY = 'cairn.conversations.v1';
const uid = () => Math.random().toString(36).slice(2, 10);

// Load saved conversations
function loadConvos(userId) {
  try {
    const raw = JSON.parse(
      localStorage.getItem(`${STORE_KEY}.${userId || 'local'}`) || '{}'
    );

    for (const key of Object.keys(raw)) {
      raw[key] = raw[key].map((message) =>
        message.status === 'running'
          ? { ...message, status: 'stopped', pending: '' }
          : message
      );
    }

    return raw;
  } catch {
    return {};
  }
}

// Manage conversation state
function convoReducer(state, action) {
  const list = state[action.repoId] || [];

  switch (action.type) {
    case 'add':
      return {
        ...state,
        [action.repoId]: [...list, ...action.messages],
      };

    case 'event':
      return {
        ...state,
        [action.repoId]: list.map((message) =>
          message.id === action.id
            ? applyEvent(message, action.ev)
            : message
        ),
      };

    case 'finish':
      return {
        ...state,
        [action.repoId]: list.map((message) =>
          message.id === action.id && message.status === 'running'
            ? {
                ...message,
                status: action.status,
                error: action.error || message.error,
                pending: '',
              }
            : message
        ),
      };

    case 'clear':
      return {
        ...state,
        [action.repoId]: [],
      };

    case 'drop': {
      const next = { ...state };
      delete next[action.repoId];
      return next;
    }

    default:
      return state;
  }
}

// Main application
export default function App() {
  const { user, signOut } = useAuth();

  const [repos, setRepos] = useState([]);
  const [activeId, setActiveId] = useState(
    () => localStorage.getItem('cairn.active') || null
  );

  const [health, setHealth] = useState(null);
  const [apiDown, setApiDown] = useState(false);
  const [tree, setTree] = useState(null);

  const [convos, dispatch] = useReducer(
    convoReducer,
    user?.id,
    loadConvos
  );

  const [adding, setAdding] = useState(false);
  const [running, setRunning] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const [viewer, setViewer] = useState({
    tabs: [],
    active: null,
    focus: null,
  });

  const [viewerWidth, setViewerWidth] = useState(
    () => +localStorage.getItem('cairn.viewerWidth') || 560
  );

  const abortRef = useRef(null);

  const repo = repos.find((item) => item.id === activeId) || null;
  const messages = (repo && convos[repo.id]) || [];

  // Load repositories
  const refresh = useCallback(async () => {
    try {
      const list = await api.repos();
      setRepos(list);
      setApiDown(false);
      return list;
    } catch {
      setApiDown(true);
      return null;
    }
  }, []);

  // Initialize API and repository data
  useEffect(() => {
    api.health()
      .then(setHealth)
      .catch(() => setApiDown(true));

    refresh();
  }, [refresh]);

  // Poll repositories while processing
  useEffect(() => {
    const hasPendingRepos = repos.some((item) =>
      ['queued', 'cloning', 'indexing'].includes(item.status)
    );

    if (!apiDown && !hasPendingRepos) {
      return;
    }

    const interval = setInterval(refresh, apiDown ? 4000 : 1000);

    return () => clearInterval(interval);
  }, [repos, apiDown, refresh]);

  // Maintain active repository
  useEffect(() => {
    if (
      repos.length &&
      !repos.some((item) => item.id === activeId)
    ) {
      setActiveId(repos[0].id);
    }
  }, [repos, activeId]);

  useEffect(() => {
    if (activeId) {
      localStorage.setItem('cairn.active', activeId);
    }
  }, [activeId]);

  // Load repository file tree
  const readyId = repo?.status === 'ready' ? repo.id : null;

  useEffect(() => {
    setTree(null);

    if (readyId) {
      api.tree(readyId)
        .then(setTree)
        .catch(() => setTree(null));
    }
  }, [readyId]);

  // Reset viewer when repository changes
  useEffect(() => {
    setViewer({
      tabs: [],
      active: null,
      focus: null,
    });
  }, [activeId]);

  // Save conversations
  useEffect(() => {
    const clean = Object.fromEntries(
      Object.entries(convos).map(([key, value]) => [
        key,
        value.slice(-30),
      ])
    );

    try {
      localStorage.setItem(
        `${STORE_KEY}.${user?.id || 'local'}`,
        JSON.stringify(clean)
      );
    } catch {
      // Storage may be full
    }
  }, [convos, user?.id]);

  // Open files in code viewer
  const openFile = useCallback((path, start, end) => {
    setViewer((current) => ({
      tabs: current.tabs.includes(path)
        ? current.tabs
        : [...current.tabs, path],
      active: path,
      focus: start
        ? {
            path,
            start,
            end: end || start,
            nonce: Date.now(),
          }
        : null,
    }));
  }, []);

  // Close viewer tab
  const closeTab = (path) => {
    setViewer((current) => {
      const tabs = current.tabs.filter((item) => item !== path);

      return {
        tabs,
        active:
          current.active === path
            ? tabs[tabs.length - 1] || null
            : current.active,
        focus: current.focus,
      };
    });
  };

  // Resize code viewer
  const startResize = (event) => {
    event.preventDefault();

    const move = (ev) => {
      const width = Math.min(
        Math.max(window.innerWidth - ev.clientX, 320),
        window.innerWidth - 640
      );

      setViewerWidth(width);

      localStorage.setItem(
        'cairn.viewerWidth',
        String(Math.round(width))
      );
    };

    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };

    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  // Send chat message
  const send = async (question) => {
    if (!repo || running) {
      return;
    }

    const repoId = repo.id;

    const history = (convos[repoId] || [])
      .filter(
        (message) =>
          message.role === 'user' ||
          (message.role === 'agent' && message.answer)
      )
      .slice(-8)
      .map((message) =>
        message.role === 'user'
          ? { role: 'user', content: message.text }
          : { role: 'assistant', content: message.answer }
      );

    const agentId = uid();

    dispatch({
      type: 'add',
      repoId,
      messages: [
        {
          id: uid(),
          role: 'user',
          text: question,
        },
        newAgentMessage(agentId),
      ],
    });

    const controller = new AbortController();
    abortRef.current = controller;
    setRunning(true);

    try {
      await streamChat(
        repoId,
        question,
        history,
        (event) =>
          dispatch({
            type: 'event',
            repoId,
            id: agentId,
            ev: event,
          }),
        controller.signal
      );

      dispatch({
        type: 'finish',
        repoId,
        id: agentId,
        status: 'error',
        error: 'The connection closed before the agent finished.',
      });
    } catch (error) {
      if (error.name === 'AbortError') {
        dispatch({
          type: 'finish',
          repoId,
          id: agentId,
          status: 'stopped',
        });
      } else {
        dispatch({
          type: 'finish',
          repoId,
          id: agentId,
          status: 'error',
          error: error.message,
        });
      }
    } finally {
      setRunning(false);
      abortRef.current = null;
    }
  };

  // Stop active chat request
  const stop = () => {
    abortRef.current?.abort();
  };

  // Handle repository addition
  const onAdded = async (repository) => {
    setAdding(false);
    await refresh();
    setActiveId(repository.id);
  };

  // Delete repository
  const onDelete = async (repository) => {
    if (
      !window.confirm(
        `Remove "${repository.name}" from Cairn? Files you pointed at are not deleted.`
      )
    ) {
      return;
    }

    await api.deleteRepo(repository.id).catch(() => {});

    dispatch({
      type: 'drop',
      repoId: repository.id,
    });

    if (repository.id === activeId) {
      setActiveId(null);
    }

    refresh();
  };

  // Track files touched during chat
  const touched = useMemo(
    () => filesTouched(messages),
    [messages]
  );

  // Handle logout
  const handleLogout = () => {
    abortRef.current?.abort();
    signOut();
  };

  // Main workspace UI
  return (
    <div
      className={`app ${
        menuOpen ? 'menu-open' : ''
      } ${
        viewer.tabs.length ? 'has-viewer' : ''
      }`}
      style={{
        '--viewer-w': `${viewerWidth}px`,
      }}
    >
      {/* Logout button */}
      <div className="account-pill">
        <button
          type="button"
          onClick={handleLogout}
          title="Sign out"
          aria-label="Sign out"
          className="logout-icon"
        >
          <LogOut size={18} />
        </button>
      </div>

      {/* Sidebar */}
      <div
        className="side-slot"
        onClick={() => setMenuOpen(false)}
      >
        <div onClick={(event) => event.stopPropagation()}>
          <Sidebar
            repos={repos}
            activeId={activeId}
            onSelect={(id) => {
              setActiveId(id);
              setMenuOpen(false);
            }}
            onAdd={() => setAdding(true)}
            onDelete={onDelete}
            tree={tree}
            activePath={viewer.active}
            onOpenFile={(path) => {
              openFile(path);
              setMenuOpen(false);
            }}
            touched={touched}
          />
        </div>
      </div>

      {/* Chat */}
      <Chat
        repo={repo}
        messages={messages}
        health={health}
        apiDown={apiDown}
        running={running}
        onSend={send}
        onStop={stop}
        onOpen={openFile}
        onClear={() =>
          repo &&
          dispatch({
            type: 'clear',
            repoId: repo.id,
          })
        }
        onMenu={() => setMenuOpen(true)}
      />

      {/* Code viewer */}
      <div className="viewer-slot">
        <div
          className="resizer"
          onPointerDown={startResize}
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize code panel"
        />

        <CodeViewer
          key={activeId}
          repoId={activeId}
          tabs={viewer.tabs}
          active={viewer.active}
          focus={viewer.focus}
          onSelect={(path) =>
            setViewer((current) => ({
              ...current,
              active: path,
            }))
          }
          onClose={closeTab}
          onJump={openFile}
        />
      </div>

      {/* Add repository dialog */}
      {adding && (
        <AddRepoDialog
          onClose={() => setAdding(false)}
          onAdded={onAdded}
          allowLocal={health?.allow_local_paths !== false}
        />
      )}
    </div>
  );
}
