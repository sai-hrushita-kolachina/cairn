import { useState } from 'react';
import GoogleSignIn from '../../components/GoogleSignIn/GoogleSignIn.jsx';
import Logo from '../../components/Logo/Logo.jsx';
import { ArrowRight, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../../context/AuthContext.jsx';
import './Login.css';

export default function Login() {
  const { signIn, signInGoogle } = useAuth();

  const googleClientId =
    import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

  // Form state
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  // Handle email and password login
  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);

    try {
      await signIn(email, password);
      window.location.href = '/app';
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  // Handle Google login
  const googleSuccess = async (response) => {
    setError('');
    setBusy(true);

    try {
      await signInGoogle(response);
      window.location.href = '/app';
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card">

        {/* CAIRN BRANDING */}
        <div className="auth-brand">
          <Logo size={33} />
          <span>CAIRN</span>
        </div>

        {/* HEADING */}
        <header className="auth-heading">
          <h1>User Login</h1>
          <p>Sign in to access code reading agent.</p>
        </header>

        {/* LOGIN FORM */}
        <form className="auth-form" onSubmit={submit}>
          <label>Email</label>

          <input
            type="email"
            autoComplete="email"
            placeholder="you@gmail.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          <label>Password</label>

          <div className="password-wrap">
            <input
              type={show ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            <button
              type="button"
              onClick={() => setShow(!show)}
              aria-label={show ? 'Hide password' : 'Show password'}
            >
              {show ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>

          {/* ERROR MESSAGE */}
          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}

          {/* SIGN IN BUTTON */}
          <button className="auth-submit" disabled={busy}>
            {busy ? (
              'Signing in…'
            ) : (
              <>
                Sign in
                <ArrowRight size={19} />
              </>
            )}
          </button>
        </form>

        {/* DIVIDER */}
        <div className="auth-divider">
          <span />
          <strong>OR</strong>
          <span />
        </div>

        {/* GOOGLE SIGN IN */}
        <GoogleSignIn
          clientId={googleClientId}
          onCredential={googleSuccess}
          onError={setError}
          text="signin_with"
        />

        {/* CREATE ACCOUNT */}
        <p className="auth-switch">
          Don't have an account?
          <a href="/signup">Create account</a>
        </p>

        {/* SECURITY */}
        <div className="auth-secure">
          <i />
          Secure user authentication
        </div>

      </section>
    </main>
  );
}
