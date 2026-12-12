import { useCallback, useEffect, useMemo, useState } from 'react';
import DitherVeil from './components/DitherVeil.jsx';
import { api, DEFAULT_PREFERENCES, SAMPLE_DIGEST, TIMEZONES } from './lib/api.js';

const CATEGORY_OPTIONS = [
  { value: 'primary', label: 'Primary inbox' },
  { value: 'updates', label: 'Updates (receipts, confirmations)' },
  { value: 'promotions', label: 'Promotions & offers' },
  { value: 'social', label: 'Social notifications' },
  { value: 'forums', label: 'Forums & lists' }
];

const BACKGROUNDS = [
  { name: 'Aurora', src: 'https://images.unsplash.com/photo-1737071371043-761e02b1ef95?q=80&w=1600&auto=format&fit=crop' },
  { name: 'Mountains', src: 'https://images.unsplash.com/photo-1469474968028-56623f02e42e?q=80&w=1600&auto=format&fit=crop' },
  { name: 'Ocean', src: 'https://images.unsplash.com/photo-1505118380757-91f5f5632de0?q=80&w=1600&auto=format&fit=crop' },
  { name: 'City night', src: 'https://images.unsplash.com/photo-1519501025264-65ba15a82390?q=80&w=1600&auto=format&fit=crop' }
];

function parseList(text) {
  return text
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function Section({ title, icon, items, tone }) {
  if (!items?.length) return null;
  return (
    <section className={`digest-section tone-${tone}`}>
      <h3>
        <span aria-hidden="true">{icon}</span> {title}
        <span className="count">{items.length}</span>
      </h3>
      <ul>
        {items.map((item, i) => (
          <li key={`${item.from}-${item.subject}-${i}`}>
            <p className="item-head">
              <strong>{item.from}</strong>
              <span className="item-subject">{item.subject}</span>
            </p>
            <p className="item-summary">{item.summary}</p>
            {item.action && <p className="item-action">→ {item.action}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function App() {
  const [view, setView] = useState('digest');
  const [prefs, setPrefs] = useState(DEFAULT_PREFERENCES);
  const [digest, setDigest] = useState(null);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [bgIndex, setBgIndex] = useState(0);
  const [includeSendersText, setIncludeSendersText] = useState('');
  const [excludeSendersText, setExcludeSendersText] = useState('');
  const [keywordsText, setKeywordsText] = useState('');
  const [excludeKeywordsText, setExcludeKeywordsText] = useState('');

  const isDemo = !status?.backend || status?.demo;
  const activeDigest = digest || SAMPLE_DIGEST;
  const summary = activeDigest.summary || {};
  const todayLabel = useMemo(
    () =>
      new Date().toLocaleDateString(undefined, {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
        year: 'numeric'
      }),
    []
  );

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [st, pf, dg] = await Promise.all([api.getStatus(), api.getPreferences(), api.getLatestDigest()]);
      setStatus(st);
      setPrefs({ ...DEFAULT_PREFERENCES, ...(pf || {}) });
      setDigest(dg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    setIncludeSendersText((prefs.include_senders || []).join('\n'));
    setExcludeSendersText((prefs.exclude_senders || []).join('\n'));
    setKeywordsText((prefs.include_keywords || []).join(', '));
    setExcludeKeywordsText((prefs.exclude_keywords || []).join(', '));
  }, [prefs.include_senders, prefs.exclude_senders, prefs.include_keywords, prefs.exclude_keywords]);

  const toggleCategory = (value) => {
    setPrefs((prev) => {
      const next = new Set(prev.categories || []);
      if (next.has(value)) next.delete(value);
      else next.add(value);
      return { ...prev, categories: [...next] };
    });
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    const payload = {
      ...prefs,
      include_senders: parseList(includeSendersText),
      exclude_senders: parseList(excludeSendersText),
      include_keywords: parseList(keywordsText),
      exclude_keywords: parseList(excludeKeywordsText)
    };
    try {
      const saved = await api.savePreferences(payload);
      setPrefs(saved.preferences);
      setMessage('Preferences saved. Your next digest will use these filters.');
    } catch (err) {
      setError(`Could not save: ${err.message}. The backend may not be running yet — your choices are kept on this screen.`);
      setPrefs(payload);
    } finally {
      setBusy(false);
    }
  };

  const handleRunNow = async () => {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const result = await api.runNow();
      setDigest(result.digest);
      setMessage(`Digest generated from ${result.digest.email_count} email(s).`);
      setView('digest');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="app-shell">
      <div className="bg-layer" aria-hidden="true">
        <DitherVeil
          src={BACKGROUNDS[bgIndex].src}
          fit="cover"
          pattern="floyd"
          pixelSize={3}
          levels={3}
          palette="duotone"
          inkColor="#0b0a14"
          paperColor="#efe9dc"
          rimColor="#a78bfa"
          rim={0.12}
          revealRadius={240}
          softness={0.55}
          linger={1.4}
          wander
          clickBurst
        />
      </div>
      <div className="bg-scrim" aria-hidden="true" />

      <main className="app-main">
        <header className="topbar">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">✉</span>
            <div>
              <p className="brand-name">Daily Digest</p>
              <p className="brand-sub">Your Gmail, summarized once a day</p>
            </div>
          </div>

          <nav className="tabs" aria-label="Views">
            <button type="button" className={view === 'digest' ? 'tab active' : 'tab'} onClick={() => setView('digest')}>
              Today&apos;s digest
            </button>
            <button type="button" className={view === 'settings' ? 'tab active' : 'tab'} onClick={() => setView('settings')}>
              Preferences
            </button>
          </nav>

          <div className="header-actions">
            <label className="bg-picker">
              <span>Backdrop</span>
              <select value={bgIndex} onChange={(e) => setBgIndex(Number(e.target.value))} aria-label="Background image">
                {BACKGROUNDS.map((bg, i) => (
                  <option key={bg.name} value={i}>
                    {bg.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" className="btn-primary" onClick={handleRunNow} disabled={busy}>
              {busy ? 'Working…' : 'Run digest now'}
            </button>
          </div>
        </header>

        {(message || error) && (
          <div className={error ? 'alert alert-error' : 'alert alert-ok'} role="status">
            {error || message}
          </div>
        )}

        {status && (
          <p className="status-line">
            {isDemo ? (
              <>Demo mode — connect the Python backend (see the setup guide) to read your real Gmail.</>
            ) : (
              <>
                Gmail {status.gmail_connected ? 'connected' : 'not connected yet'} · Summarizer{' '}
                {status.anthropic_key ? 'ready' : 'needs an API key'} · Daily time {prefs.digest_time} ({prefs.timezone})
              </>
            )}
          </p>
        )}

        {loading ? (
          <p className="loading">Loading your digest…</p>
        ) : view === 'digest' ? (
          <div className="digest-layout">
            <section className="panel digest-panel">
              <p className="eyebrow">{todayLabel}</p>
              <h1>{summary.headline || 'Your day at a glance'}</h1>
              <p className="digest-meta">
                {activeDigest.email_count} email{activeDigest.email_count === 1 ? '' : 's'} summarized
                {activeDigest.generated_at ? ` · ${new Date(activeDigest.generated_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : ''}
                {isDemo ? ' · sample data' : ''}
              </p>
              <Section title="Needs attention" icon="🔴" items={summary.urgent} tone="urgent" />
              <Section title="Actions needed" icon="🟡" items={summary.actions} tone="actions" />
              <Section title="FYI" icon="🔵" items={summary.fyi} tone="fyi" />
              <Section title="Newsletters & reading" icon="🟣" items={summary.newsletters} tone="news" />
            </section>

            <aside className="panel side-panel">
              <h2>How it works</h2>
              <ol>
                <li>At <strong>{prefs.digest_time}</strong> ({prefs.timezone}), the app reads today&apos;s Gmail.</li>
                <li>Only mail matching your preferences is included — nothing else is opened.</li>
                <li>AI groups it into urgent, actions, FYI and newsletters.</li>
                <li>Move your mouse over the backdrop — the folded photo reveals itself. Click for a shockwave.</li>
              </ol>
              <h2>Your filters</h2>
              <ul className="filter-summary">
                <li>Categories: {(prefs.categories || []).join(', ') || 'all'}</li>
                <li>{prefs.unread_only ? 'Unread mail only' : 'Read + unread mail'}</li>
                <li>Up to {prefs.max_emails} emails per day</li>
              </ul>
              <button type="button" className="btn-ghost" onClick={() => setView('settings')}>
                Change preferences →
              </button>
            </aside>
          </div>
        ) : (
          <form className="panel settings-panel" onSubmit={handleSave}>
            <p className="eyebrow">Preferences</p>
            <h1>What should your digest include?</h1>
            <p className="muted">These choices become the Gmail search used every day. Change them any time.</p>

            <div className="grid-2">
              <label className="field">
                <span>Digest time</span>
                <input type="time" value={prefs.digest_time} onChange={(e) => setPrefs({ ...prefs, digest_time: e.target.value })} required />
              </label>
              <label className="field">
                <span>Timezone</span>
                <select value={prefs.timezone} onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })}>
                  {TIMEZONES.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz.replace(/_/g, ' ')}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <fieldset className="field">
              <legend>Mail categories to include</legend>
              <div className="checks">
                {CATEGORY_OPTIONS.map((option) => (
                  <label key={option.value} className="check">
                    <input
                      type="checkbox"
                      checked={(prefs.categories || []).includes(option.value)}
                      onChange={() => toggleCategory(option.value)}
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="grid-2">
              <label className="field">
                <span>Only from these senders (optional, one per line)</span>
                <textarea rows={4} value={includeSendersText} onChange={(e) => setIncludeSendersText(e.target.value)} placeholder="boss@company.com&#10;news@newsletter.com" />
              </label>
              <label className="field">
                <span>Never from these senders (one per line)</span>
                <textarea rows={4} value={excludeSendersText} onChange={(e) => setExcludeSendersText(e.target.value)} placeholder="spam@offers.com" />
              </label>
              <label className="field">
                <span>Must contain these keywords (optional)</span>
                <input value={keywordsText} onChange={(e) => setKeywordsText(e.target.value)} placeholder="invoice, receipt, deadline" />
              </label>
              <label className="field">
                <span>Exclude these keywords (optional)</span>
                <input value={excludeKeywordsText} onChange={(e) => setExcludeKeywordsText(e.target.value)} placeholder="unsubscribe, sale ends" />
              </label>
            </div>

            <div className="grid-2">
              <label className="check big">
                <input type="checkbox" checked={prefs.unread_only} onChange={(e) => setPrefs({ ...prefs, unread_only: e.target.checked })} />
                Only unread emails
              </label>
              <label className="field">
                <span>Max emails per digest: {prefs.max_emails}</span>
                <input
                  type="range"
                  min={10}
                  max={300}
                  step={10}
                  value={prefs.max_emails}
                  onChange={(e) => setPrefs({ ...prefs, max_emails: Number(e.target.value) })}
                />
              </label>
            </div>

            <div className="grid-2">
              <label className="field">
                <span>Summary style</span>
                <select value={prefs.summary_style} onChange={(e) => setPrefs({ ...prefs, summary_style: e.target.value })}>
                  <option value="bullets">Short bullets</option>
                  <option value="detailed">Detailed</option>
                  <option value="one-line">One line per email</option>
                </select>
              </label>
              <label className="field">
                <span>Summary language</span>
                <select value={prefs.language} onChange={(e) => setPrefs({ ...prefs, language: e.target.value })}>
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                  <option value="es">Spanish</option>
                  <option value="fr">French</option>
                  <option value="de">German</option>
                </select>
              </label>
            </div>

            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? 'Saving…' : 'Save preferences'}
            </button>
          </form>
        )}

        <footer className="footer">
          <p>Read-only Gmail access · Your mail is processed locally · Move the mouse to reveal the photo behind the dither veil</p>
        </footer>
      </main>
    </div>
  );
}
