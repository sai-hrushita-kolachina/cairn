const BASE = import.meta.env.VITE_API_URL || '';
const TOKEN_KEY = 'cairn.auth.token';

// Handle API requests
async function request(path, opts = {}) {
  const headers = new Headers(opts.headers || {});
  const token = localStorage.getItem(TOKEN_KEY);

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(BASE + path, { ...opts, headers });

  if (!res.ok) {
    let msg = res.statusText || `Request failed (${res.status})`;

    try {
      const body = await res.json();
      msg = typeof body.detail === 'string' ? body.detail : msg;
    } catch {
      // Ignore non-JSON error responses
    }

    throw new Error(msg);
  }

  return res.status === 204 ? null : res.json();
}

// Prepare JSON request options
const json = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body)
});

// Authentication API
export const authApi = {
  login: (email, password) =>
    request('/api/auth/login', json('POST', { email, password })),

  register: (name, email, password) =>
    request('/api/auth/register', json('POST', { name, email, password })),

  google: (credential) =>
    request('/api/auth/google', json('POST', { credential })),

  me: (token) =>
    request('/api/auth/me', {
      headers: { Authorization: `Bearer ${token}` }
    }),

  setPassword: (password) =>
    request('/api/auth/set-password', json('POST', { password }))
};

// Repository API
export const api = {
  health: () => request('/api/health'),

  repos: () => request('/api/repos'),

  addRepo: (kind, value) =>
    request('/api/repos', json('POST', { kind, value })),

  uploadRepo: (file) => {
    const form = new FormData();
    form.append('file', file);

    return request('/api/repos/upload', {
      method: 'POST',
      body: form
    });
  },

  deleteRepo: (id) =>
    request(`/api/repos/${id}`, { method: 'DELETE' }),

  tree: (id) =>
    request(`/api/repos/${id}/tree`),

  file: (id, path) =>
    request(`/api/repos/${id}/file?path=${encodeURIComponent(path)}`)
};

// Stream chat responses using Server-Sent Events
export async function streamChat(repoId, question, history, onEvent, signal) {
  const headers = new Headers({
    'Content-Type': 'application/json'
  });

  const token = localStorage.getItem(TOKEN_KEY);

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`${BASE}/api/repos/${repoId}/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ question, history }),
    signal
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;

    try {
      msg = (await res.json()).detail || msg;
    } catch {
      // Ignore non-JSON error responses
    }

    throw new Error(msg);
  }

  // Read and decode the response stream
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  for (;;) {
    const { value, done } = await reader.read();

    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    let cut;

    // Process complete SSE frames
    while ((cut = buffer.indexOf('\n\n')) >= 0) {
      const frame = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);

      for (const line of frame.split('\n')) {
        if (line.startsWith('data: ')) {
          onEvent(JSON.parse(line.slice(6)));
        }
      }
    }
  }
}
