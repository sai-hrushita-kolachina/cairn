import { useEffect, useRef } from 'react';
import "./GoogleSignIn.css";
let initializedClientId = null;

export default function GoogleSignIn({
  clientId,
  onCredential,
  onError,
  text = 'signin_with',
}) {
  const host = useRef(null);
  const credentialHandler = useRef(onCredential);
  const errorHandler = useRef(onError);

  credentialHandler.current = onCredential;
  errorHandler.current = onError;

  useEffect(() => {
    if (!clientId || !host.current) return;

    let timer;
    let observer;
    let cancelled = false;

    const renderButton = () => {
      const element = host.current;

      if (!element || !window.google?.accounts?.id) return;

      const width = Math.floor(element.getBoundingClientRect().width);

      if (width <= 0) return;

      if (initializedClientId !== clientId) {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => {
            credentialHandler.current?.(response.credential);
          },
          auto_select: false,
        });

        initializedClientId = clientId;
      }

      element.innerHTML = '';

      window.google.accounts.id.renderButton(element, {
        theme: 'outline',
        size: 'large',
        shape: 'rectangular',
        text,
        width: element.clientWidth || width,
      });
    };

    const loadGoogle = () => {
      if (cancelled) return;

      if (window.google?.accounts?.id) {
        renderButton();

        observer = new ResizeObserver(() => {
          renderButton();
        });

        if (host.current) {
          observer.observe(host.current);
        }

        return;
      }

      timer = window.setTimeout(loadGoogle, 150);
    };

    loadGoogle();

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      observer?.disconnect();

      if (host.current) {
        host.current.innerHTML = '';
      }
    };
  }, [clientId, text]);

  return (
    <div className="google-wrap">
      <div
        ref={host}
        className="google-button-host"
      />

      {!clientId && (
        <p className="oauth-unconfigured">
          Google sign-in will be available after
          VITE_GOOGLE_CLIENT_ID is configured.
        </p>
      )}
    </div>
  );
}