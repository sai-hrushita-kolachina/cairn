import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import { authApi } from '../api.js';

const AuthContext = createContext(null);
const TOKEN_KEY = 'cairn.auth.token';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);

  const [token, setToken] = useState(() => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch (error) {
      console.warn('Could not read token:', error);
      return null;
    }
  });

  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState(null);

  // Validate and restore the saved session
  useEffect(() => {
    let cancelled = false;

    const validateSession = async () => {
      if (!token) {
        setUser(null);
        setAuthError(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      setAuthError(null);

      try {
        const data = await authApi.me(token);

        if (cancelled) return;

        setUser(data.user);
        setAuthError(null);

      } catch (error) {
        if (cancelled) return;

        console.error('CAIRN session validation failed:', error);

        // Invalid or expired token
        if (error.status === 401 || error.status === 403) {
          try {
            localStorage.removeItem(TOKEN_KEY);
          } catch (storageError) {
            console.warn('Could not remove token:', storageError);
          }

          setToken(null);
          setUser(null);
          setAuthError(null);

        } else {
          // Network/server error: preserve the existing token.
          setAuthError(
            'Unable to verify your session. Please check your connection and retry.'
          );
        }

      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    validateSession();

    return () => {
      cancelled = true;
    };
  }, [token]);

  // Save successful authentication
  const acceptSession = useCallback((data) => {
    if (!data?.access_token || !data?.user) {
      throw new Error('Invalid authentication response from server.');
    }

    try {
      localStorage.setItem(TOKEN_KEY, data.access_token);
    } catch (error) {
      console.error('Could not save authentication token:', error);
      throw new Error('Could not save your session. Check browser storage settings.');
    }

    setToken(data.access_token);
    setUser(data.user);
    setAuthError(null);
    setLoading(false);
  }, []);

  // Clear authentication
  const rejectSession = useCallback(() => {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch (error) {
      console.warn('Could not remove authentication token:', error);
    }

    setToken(null);
    setUser(null);
    setAuthError(null);
    setLoading(false);
  }, []);

  // Email/password login
  const signIn = useCallback(
    async (email, password) => {
      try {
        const data = await authApi.login(email, password);
        acceptSession(data);
        return data;
      } catch (error) {
        setLoading(false);
        throw error;
      }
    },
    [acceptSession]
  );

  // Register
  const signUp = useCallback(
    async (name, email, password) => {
      try {
        const data = await authApi.register(name, email, password);
        acceptSession(data);
        return data;
      } catch (error) {
        setLoading(false);
        throw error;
      }
    },
    [acceptSession]
  );

  // Google login
  const signInGoogle = useCallback(
    async (credential) => {
      try {
        const data = await authApi.google(credential);
        acceptSession(data);
        return data;
      } catch (error) {
        setLoading(false);
        throw error;
      }
    },
    [acceptSession]
  );

  // Set password
  const setPassword = useCallback(async (password) => {
    const data = await authApi.setPassword(password);

    setUser(data.user);

    return data;
  }, []);

  // Retry session validation
  const retryAuth = useCallback(() => {
    setAuthError(null);
    setLoading(true);

    // Trigger a fresh validation using the existing token.
    setToken((currentToken) => currentToken);
  }, []);

  // Logout
  const signOut = useCallback(() => {
    rejectSession();
  }, [rejectSession]);

  const value = useMemo(
    () => ({
      user,
      token,
      loading,
      authError,
      signIn,
      signUp,
      signInGoogle,
      setPassword,
      signOut,
      retryAuth,
    }),
    [
      user,
      token,
      loading,
      authError,
      signIn,
      signUp,
      signInGoogle,
      setPassword,
      signOut,
      retryAuth,
    ]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
