const TIMEZONES = [
  'Asia/Kolkata',
  'Asia/Dubai',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Europe/London',
  'Europe/Berlin',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Australia/Sydney',
  'UTC'
];

export const DEFAULT_PREFERENCES = {
  digest_time: '20:00',
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
  categories: ['primary', 'updates', 'promotions'],
  unread_only: false,
  include_senders: [],
  exclude_senders: [],
  include_keywords: [],
  exclude_keywords: [],
  max_emails: 100,
  summary_style: 'bullets',
  language: 'en'
};

export const SAMPLE_DIGEST = {
  date: new Date().toISOString().slice(0, 10),
  generated_at: null,
  model: 'sample',
  email_count: 24,
  summary: {
    headline: 'Sample digest — connect Gmail and run your first digest to see your real summary here.',
    urgent: [
      {
        from: 'Your Bank',
        subject: 'Action required: verify your recent transaction',
        summary: 'A large transaction was flagged and needs your confirmation within 24 hours.',
        action: 'Verify the transaction in your banking app'
      }
    ],
    actions: [
      {
        from: 'Team Lead',
        subject: 'Please review the Q3 report by Friday',
        summary: 'They asked for your feedback on the draft before the client review.',
        action: 'Read and comment on the shared document'
      },
      {
        from: 'Airline',
        subject: 'Your flight check-in is now open',
        summary: 'Check-in opened for your trip tomorrow morning.',
        action: 'Check in and download your boarding pass'
      }
    ],
    fyi: [
      {
        from: 'HR Department',
        subject: 'Office closed Monday for a public holiday',
        summary: 'The office will remain closed; support lines stay available online.'
      }
    ],
    newsletters: [
      {
        from: 'Tech Weekly',
        subject: 'This week in AI: new models, tools and funding rounds',
        summary: 'Roundup of model releases, developer tools, and startup funding.'
      }
    ]
  }
};

// Use VITE_API_URL in production, otherwise relative paths for dev proxy
const BASE = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  async getStatus() {
    try {
      return await request('/api/status');
    } catch {
      return { backend: false, gmail_credentials: false, gmail_connected: false, anthropic_key: false, demo: true };
    }
  },
  async getPreferences() {
    try {
      return await request('/api/prefs');
    } catch {
      return { ...DEFAULT_PREFERENCES };
    }
  },
  async savePreferences(preferences) {
    return request('/api/prefs', { method: 'POST', body: JSON.stringify(preferences) });
  },
  async getLatestDigest() {
    try {
      // Get today's date in YYYY-MM-DD format
      const today = new Date().toISOString().slice(0, 10);
      return await request(`/api/digest?date=${today}`);
    } catch {
      return null;
    }
  },
  async runNow() {
    return request('/api/digest/run', { method: 'POST', body: '{}' });
  }
};

export { TIMEZONES };
