import React from 'react';
import { BookOpen, GitBranch, MessageSquare, Library, Settings, Wifi } from 'lucide-react';

interface NavbarProps {
  activeTab: 'catalog' | 'reader' | 'flowchart' | 'chatbot' | 'provider-settings';
  setActiveTab: (tab: 'catalog' | 'reader' | 'flowchart' | 'chatbot' | 'provider-settings') => void;
  activeBookTitle: string;
}

export const Navbar: React.FC<NavbarProps & { activeProviderName?: string }> = ({ activeTab, setActiveTab, activeBookTitle, activeProviderName }) => {
  return (
    <header className="app-header">
      <div className="brand-container">
        <div className="brand-logo">📖 Story Alternator</div>
        <span className="brand-badge">React Techstack v2.0</span>
      </div>

      <nav className="nav-tabs">
        <button
          className={`nav-tab ${activeTab === 'catalog' ? 'active' : ''}`}
          onClick={() => setActiveTab('catalog')}
        >
          <Library size={16} /> Enterprise Catalog
        </button>
        <button
          className={`nav-tab ${activeTab === 'reader' ? 'active' : ''}`}
          onClick={() => setActiveTab('reader')}
        >
          <BookOpen size={16} /> Story Reader
        </button>
        <button
          className={`nav-tab ${activeTab === 'flowchart' ? 'active' : ''}`}
          onClick={() => setActiveTab('flowchart')}
        >
          <GitBranch size={16} /> Story Tree Flowchart
        </button>
        <button
          className={`nav-tab ${activeTab === 'chatbot' ? 'active' : ''}`}
          onClick={() => setActiveTab('chatbot')}
        >
          <MessageSquare size={16} /> AI Assistant
        </button>
        <button
          className={`nav-tab ${activeTab === 'provider-settings' ? 'active' : ''}`}
          onClick={() => setActiveTab('provider-settings')}
        >
          <Settings size={16} /> AI Providers
        </button>
      </nav>

      <div style={{ fontSize: '0.85rem', color: '#94a3b8', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
        Active: <span style={{ color: '#ffffff' }}>{activeBookTitle}</span>
        <div className="provider-status-indicator">
          <Wifi size={12} style={{ color: '#22c55e' }} />
          <span style={{ color: '#22c55e', fontSize: '0.75rem' }}>{activeProviderName}</span>
        </div>
      </div>
    </header>
  );
};
