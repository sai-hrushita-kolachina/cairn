import { useState } from 'react';
import GoogleSignIn from '../../components/GoogleSignIn/GoogleSignIn.jsx';
import Logo from '../../components/Logo/Logo.jsx';
import { ArrowRight, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../../context/AuthContext.jsx';
import './Signup.css';

export default function Signup() {
  const { signUp, signInGoogle } = useAuth();

  const googleClientId =
    import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

  // Form state
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  // Handle user registration
  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);

    try {
      await signUp(name, email, password);
      window.location.href = '/app';
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  // Handle Google signup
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
          <h1>Create your account</h1>
          <p>Join the code reading agent's workspace.</p>
        </header>

        {/* SIGNUP FORM */}
        <form className="auth-form" onSubmit={submit}>
          <label>Full name</label>

          <input
            type="text"
            autoComplete="name"
            placeholder="Your name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />

          <label>Your email</label>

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
              autoComplete="new-password"
              minLength={8}
              placeholder="At least 8 characters"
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

          {/* CREATE ACCOUNT BUTTON */}
          <button className="auth-submit" disabled={busy}>
            {busy ? (
              'Creating account…'
            ) : (
              <>
                Create account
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

        {/* GOOGLE SIGNUP */}
        <GoogleSignIn
          clientId={googleClientId}
          onCredential={googleSuccess}
          onError={setError}
          text="signup_with"
        />

        {/* LOGIN LINK */}
        <p className="auth-switch">
          Already have an account?
          <a href="/login">Sign in</a>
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
