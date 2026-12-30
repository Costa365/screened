import { useState, useEffect, FormEvent } from 'react';
import { Layout } from '../components/layout/Layout';
import { api, ApiKey, ApiKeyCreated } from '../api/client';

const MCP_URL = 'https://mcp-screened.costa365.site/mcp';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

// The API returns UTC timestamps without an offset.
function formatTimestamp(value: string) {
  return dateFormat.format(new Date(`${value}Z`));
}

function errorMessage(err: unknown, fallback: string) {
  return err instanceof Error ? err.message : fallback;
}

function NewKey({ apiKey, onDone }: { apiKey: ApiKeyCreated; onDone: () => void }) {
  const [copyStatus, setCopyStatus] = useState('');

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(apiKey.key);
      setCopyStatus('Copied');
    } catch {
      setCopyStatus('Copy failed. Select the key and copy it manually.');
    }
  };

  return (
    <div className="mt-4 p-4 bg-gray-700 rounded-md">
      <h3 className="font-medium text-white">Your new key: {apiKey.name}</h3>
      <p className="mt-1 text-sm text-yellow-400">Copy it now. You won't be able to see it again.</p>
      <code className="mt-3 block p-3 bg-gray-900 rounded text-sm text-gray-100 break-all select-all">
        {apiKey.key}
      </code>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={handleCopy}
          className="px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white font-medium rounded-md transition-colors"
        >
          Copy key
        </button>
        <button type="button" onClick={onDone} className="text-gray-300 hover:text-white text-sm">
          Done
        </button>
        <span role="status" className="text-sm text-gray-300">{copyStatus}</span>
      </div>
    </div>
  );
}

export function ApiKeysPage() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [name, setName] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [newKey, setNewKey] = useState<ApiKeyCreated | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listApiKeys()
      .then(setKeys)
      .catch(err => setError(errorMessage(err, 'Failed to load API keys')))
      .finally(() => setIsLoading(false));
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    setError(null);
    try {
      const created = await api.createApiKey(name.trim());
      setNewKey(created);
      setKeys(current => [created, ...current]);
      setName('');
    } catch (err) {
      setError(errorMessage(err, 'Failed to create API key'));
    } finally {
      setIsCreating(false);
    }
  };

  const handleRevoke = async (key: ApiKey) => {
    if (!window.confirm(`Revoke "${key.name}"? Anything using this key will lose access.`)) return;
    setError(null);
    try {
      await api.revokeApiKey(key.id);
      setKeys(current => current.filter(item => item.id !== key.id));
      setNewKey(current => (current?.id === key.id ? null : current));
    } catch (err) {
      setError(errorMessage(err, 'Failed to revoke API key'));
    }
  };

  return (
    <Layout>
      <div className="max-w-2xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white">API Keys</h1>

        <section className="bg-gray-800 rounded-lg p-6">
          <h2 className="text-xl font-bold text-white mb-2">Create a key</h2>
          <p className="text-gray-400 mb-4">
            A key lets an AI assistant check your films, log new ones and edit entries. It can't delete anything.
          </p>
          <form onSubmit={handleCreate} className="flex flex-col sm:flex-row gap-3 sm:items-end">
            <label className="block flex-1 text-sm text-gray-300">
              Key name
              <input
                type="text"
                value={name}
                onChange={e => setName(e.target.value)}
                maxLength={100}
                placeholder="Claude"
                className="mt-1 block w-full px-3 py-2 text-base bg-gray-700 border border-gray-600 rounded-md text-white placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
              />
            </label>
            <button
              type="submit"
              disabled={isCreating || !name.trim()}
              className="px-4 py-2 bg-primary-600 hover:bg-primary-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-medium rounded-md transition-colors"
            >
              {isCreating ? 'Creating...' : 'Create key'}
            </button>
          </form>
          {error && <div role="alert" className="mt-3 text-red-400 text-sm">{error}</div>}
          {newKey && <NewKey key={newKey.id} apiKey={newKey} onDone={() => setNewKey(null)} />}
        </section>

        <section className="bg-gray-800 rounded-lg p-6">
          <h2 className="text-xl font-bold text-white mb-4">Your keys</h2>
          {isLoading ? (
            <p className="text-gray-400">Loading...</p>
          ) : keys.length === 0 ? (
            <p className="text-gray-400">No API keys yet.</p>
          ) : (
            <ul className="divide-y divide-gray-700">
              {keys.map(key => (
                <li key={key.id} className="py-3 flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <p className="text-white font-medium truncate">{key.name}</p>
                    <p className="text-sm text-gray-400">
                      <code>{key.prefix}…</code> · Created {formatTimestamp(key.created_at)} ·{' '}
                      {key.last_used_at ? `Last used ${formatTimestamp(key.last_used_at)}` : 'Never used'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRevoke(key)}
                    aria-label={`Revoke ${key.name}`}
                    className="text-red-400 hover:text-red-300 text-sm font-medium"
                  >
                    Revoke
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="bg-gray-800 rounded-lg p-6 text-gray-400">
          <h2 className="text-xl font-bold text-white mb-4">Connect Claude</h2>
          <h3 className="font-medium text-white">Web, desktop and mobile</h3>
          <p className="mt-1 text-sm">
            In Claude, add a custom connector with the address below. For sign-in, choose API key, paste your key and
            send it as “Authorization: Bearer”.
          </p>
          <code className="mt-2 block p-3 bg-gray-900 rounded text-sm text-gray-100 break-all">{MCP_URL}</code>
          <h3 className="mt-5 font-medium text-white">Claude Code</h3>
          <p className="mt-1 text-sm">Run this command with your own key:</p>
          <code className="mt-2 block p-3 bg-gray-900 rounded text-sm text-gray-100 break-words">
            {`claude mcp add --transport http screened ${MCP_URL} --header "Authorization: Bearer YOUR_KEY"`}
          </code>
        </section>
      </div>
    </Layout>
  );
}
