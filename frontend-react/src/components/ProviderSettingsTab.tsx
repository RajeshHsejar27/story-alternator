import React, { useState } from 'react';
import type { AIProvider, ProviderStatus, ProviderType } from '../types';
import { Plus, Trash2, RefreshCw, Link, Database, X } from 'lucide-react';

const TYPE_LABELS: Record<ProviderType, string> = {
  ollama: 'Ollama (Local)',
  openrouter: 'OpenRouter',
  groq: 'Groq',
  fallback: 'Offline Fallback',
  custom: 'Custom',
};

const STATUS_COLORS: Record<string, string> = {
  connected: 'bg-green-100 text-green-800 border-green-200',
  disconnected: 'bg-gray-100 text-gray-600 border-gray-200',
  testing: 'bg-yellow-100 text-yellow-800 border-yellow-200',
  error: 'bg-red-100 text-red-800 border-red-200',
  disabled: 'bg-gray-100 text-gray-400 border-gray-200',
  undefined: 'bg-gray-100 text-gray-600 border-gray-200',
};

interface ProviderSettingsTabProps {
  providers: AIProvider[];
  onRefresh: () => void;
}

export const ProviderSettingsTab: React.FC<ProviderSettingsTabProps> = ({
  providers,
  onRefresh,
}) => {
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formData, setFormData] = useState({
    id: '',
    name: '',
    type: 'ollama' as ProviderType,
    base_url: '',
    api_key: '',
    default_model: '',
    is_enabled: true,
    priority: 100,
  });
  const [testStatus, setTestStatus] = useState<Record<string, { status: ProviderStatus; models: string[]; error?: string }>>({});

  const handleTest = async (providerId: string) => {
    setTestStatus(prev => ({ ...prev, [providerId]: { status: 'testing', models: [] } }));
    try {
      const resp = await fetch(`/api/providers/${providerId}/test`, { method: 'POST' });
      const data = await resp.json();
      setTestStatus(prev => ({
        ...prev,
        [providerId]: {
          status: data.valid ? 'connected' : 'error',
          models: data.models || [],
          error: data.error,
        },
      }));
    } catch (err) {
      setTestStatus(prev => ({
        ...prev,
        [providerId]: {
          status: 'error',
          models: [],
          error: err instanceof Error ? err.message : 'Unknown error',
        },
      }));
    }
  };

  const handleSave = async () => {
    try {
      const resp = await fetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      });
      if (!resp.ok) throw new Error('Failed to save provider');
      setFormOpen(false);
      setEditingId(null);
      onRefresh();
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Failed to save provider');
    }
  };

  const handleDelete = async (providerId: string) => {
    if (!confirm('Delete this provider?')) return;
    if (providerId === 'fallback') {
      alert('Cannot delete the fallback provider');
      return;
    }
    try {
      const resp = await fetch(`/api/providers/${providerId}`, { method: 'DELETE' });
      if (!resp.ok) throw new Error('Failed to delete provider');
      onRefresh();
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Failed to delete provider');
    }
  };

  const handleSetDefault = async (providerId: string) => {
    try {
      const resp = await fetch(`/api/providers/${providerId}/set-default`, { method: 'POST' });
      if (!resp.ok) throw new Error('Failed to set default');
      onRefresh();
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Failed to set default provider');
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value, type, checked } = e.target as HTMLInputElement & { name: string; value: string; type?: string; checked?: boolean };
    setFormData(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value,
    }));
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleSave();
  };

  const fillForm = (provider: AIProvider) => {
    setEditingId(provider.id);
    setFormData({
      id: provider.id,
      name: provider.name,
      type: provider.type,
      base_url: provider.base_url,
      api_key: provider.api_key || '',
      default_model: provider.default_model || '',
      is_enabled: provider.is_enabled,
      priority: provider.priority,
    });
    setFormOpen(true);
  };

  return (
    <div className="provider-settings-container">
      <div className="provider-header">
        <h2 className="provider-title">AI Provider Configuration</h2>
        <p className="provider-subtitle">Manage and validate AI inference providers for story generation.</p>
        <button
          className="btn-primary"
          onClick={() => { setEditingId(null); setFormData({ id: '', name: '', type: 'ollama', base_url: '', api_key: '', default_model: '', is_enabled: true, priority: 100 }); setFormOpen(true); }}
        >
          <Plus size={16} /> Add Provider
        </button>
      </div>

      <div className="provider-grid">
        {providers.length === 0 && (
          <div className="empty-state">
            <Database size={32} color="#64748b" />
            <p>No providers configured.</p>
          </div>
        )}
        {providers.map((provider) => {
          const status = testStatus[provider.id]?.status ?? provider.last_test_status;
          const models = testStatus[provider.id]?.models ?? provider.available_models ?? [];
          const error = testStatus[provider.id]?.error ?? provider.last_test_error;
          const isFallback = provider.id === 'fallback';
          const statusClass = STATUS_COLORS[status ?? 'undefined'];
          return (
            <div key={provider.id} className="provider-card">
              <div className="provider-card-header">
                <div className="provider-info">
                  <div className="provider-name">
                    {provider.name}
                    {provider.is_enabled ? '' : <span className="disabled-badge">Disabled</span>}
                  </div>
                  <div className="provider-type">{TYPE_LABELS[provider.type]}</div>
                </div>
                <div className="provider-status-badge">
                  <span className={`status-dot ${statusClass}`}></span>
                  <span className={statusClass}>{status ?? 'unknown'}</span>
                </div>
              </div>

              <div className="provider-card-body">
                <div className="provider-detail">
                  <span className="detail-label">Base URL:</span>
                  <span className="detail-value">{provider.base_url || '—'}</span>
                </div>
                {provider.default_model && (
                  <div className="provider-detail">
                    <span className="detail-label">Default Model:</span>
                    <span className="detail-value">{provider.default_model}</span>
                  </div>
                )}
                {models.length > 0 && (
                  <div className="provider-detail">
                    <span className="detail-label">Available Models:</span>
                    <span className="detail-value">{models.slice(0, 5).join(', ')}{models.length > 5 ? ` (+${models.length - 5})` : ''}</span>
                  </div>
                )}
                {error && (
                  <div className="provider-detail error-detail">
                    <span className="detail-label">Last Error:</span>
                    <span className="detail-value">{error}</span>
                  </div>
                )}
                {provider.last_tested_at && (
                  <div className="provider-detail">
                    <span className="detail-label">Last Tested:</span>
                    <span className="detail-value">{new Date(provider.last_tested_at).toLocaleString()}</span>
                  </div>
                )}
              </div>

              <div className="provider-card-actions">
                {!isFallback && (
                  <button
                    className="btn-secondary"
                    onClick={() => handleTest(provider.id)}
                    disabled={testStatus[provider.id]?.status === 'testing'}
                  >
                    {testStatus[provider.id]?.status === 'testing' ? 'Testing...' : (<><RefreshCw size={14} /> Test Connection</>)}
                  </button>
                )}
                {!isFallback && (
                  <button
                    className="btn-secondary"
                    onClick={() => handleSetDefault(provider.id)}
                  >
                    <Link size={14} /> Set Default
                  </button>
                )}
                {!isFallback && (
                  <button className="btn-secondary" onClick={() => fillForm(provider)}>
                    <X size={14} style={{ marginRight: 6 }} /> Edit
                  </button>
                )}
                {!isFallback && (
                  <button className="btn-secondary" onClick={() => handleDelete(provider.id)}>
                    <Trash2 size={14} style={{ marginRight: 6 }} /> Delete
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {formOpen && (
        <div className="modal-overlay" onClick={() => setFormOpen(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{editingId ? 'Edit Provider' : 'Add New Provider'}</h3>
              <button className="modal-close" onClick={() => setFormOpen(false)}>
                <X size={20} />
              </button>
            </div>
            <form onSubmit={handleFormSubmit} className="modal-form">
              <div className="form-group">
                <label>Provider Name</label>
                <input
                  name="name"
                  value={formData.name}
                  onChange={handleInputChange}
                  placeholder="e.g. Local Ollama"
                  required
                />
              </div>
              <div className="form-group">
                <label>Provider Type</label>
                <select name="type" value={formData.type} onChange={handleInputChange}>
                  <option value="ollama">Ollama (Local)</option>
                  <option value="openrouter">OpenRouter</option>
                  <option value="groq">Groq</option>
                  <option value="custom">Custom</option>
                </select>
              </div>
              <div className="form-group">
                <label>Base URL</label>
                <input
                  name="base_url"
                  value={formData.base_url}
                  onChange={handleInputChange}
                  placeholder="e.g. http://localhost:11434/api/generate"
                />
              </div>
              <div className="form-group">
                <label>API Key</label>
                <input
                  name="api_key"
                  type="password"
                  value={formData.api_key}
                  onChange={handleInputChange}
                  placeholder="sk-or-... (for OpenRouter/Groq)"
                />
                {formData.type === 'fallback' && <span className="form-hint">Not required for fallback</span>}
              </div>
              <div className="form-group">
                <label>Default Model</label>
                <input
                  name="default_model"
                  value={formData.default_model}
                  onChange={handleInputChange}
                  placeholder="e.g. mistral, llama3-8b-8192, mistralai/mistral-7b-instruct"
                />
              </div>
              <div className="form-group">
                <label>Priority (lower = higher priority)</label>
                <input
                  name="priority"
                  type="number"
                  value={formData.priority}
                  onChange={handleInputChange}
                  min="1"
                />
                <span className="form-hint">Providers are tried in priority order. Fallback is always last.</span>
              </div>
              <div className="form-group">
                <label>Enabled</label>
                <div className="toggle-group">
                  <button
                    className={`toggle-btn ${formData.is_enabled ? 'active' : ''}`}
                    onClick={() => setFormData(prev => ({ ...prev, is_enabled: true }))}
                  >
                    On
                  </button>
                  <button
                    className={`toggle-btn ${!formData.is_enabled ? 'active' : ''}`}
                    onClick={() => setFormData(prev => ({ ...prev, is_enabled: false }))}
                  >
                    Off
                  </button>
                </div>
              </div>
              <div className="modal-actions">
                <button type="button" className="btn-secondary" onClick={() => setFormOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn-primary">
                  {editingId ? 'Save Changes' : 'Add Provider'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
