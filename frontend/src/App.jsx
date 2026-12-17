import { useEffect } from 'react';

import Dashboard from './dashboard/dashboard.jsx';
import Login from './pages/Login/Login.jsx';
import Signup from './pages/Signup/Signup.jsx';
import { useAuth } from './context/AuthContext.jsx';

function ProtectedDashboard() {
  const { user, token, loading } = useAuth();
  const isAuthenticated = Boolean(user && token);

  useEffect(() => {
    if (!loading && !isAuthenticated) {
      window.location.replace('/login');
    }
  }, [loading, isAuthenticated]);

  if (loading) {
    return (
      <div className="auth-loading">
        Restoring your CAIRN session...
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  return <Dashboard />;
}

export default function App() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/';

  if (path === '/login') {
    return <Login />;
  }

  if (path === '/signup' || path === '/register') {
    return <Signup />;
  }

  return <ProtectedDashboard />;
}
