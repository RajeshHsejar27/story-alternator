export interface Branch {
  id: string;
  title: string;
  chapter: string;
  img: string;
  text: string;
  provider_used?: string;
}

export interface Book {
  id: string;
  title: string;
  author: string;
  coverGradient: string;
  badge: string;
  desc: string;
  activeBranchId: string;
  branches: Branch[];
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  branchId?: string;
  img?: string;
  providerUsed?: string;
}

export type ProviderType = 'ollama' | 'openrouter' | 'groq' | 'fallback' | 'custom';

export type ProviderStatus = 'connected' | 'disconnected' | 'testing' | 'error' | 'disabled';

export interface AIProvider {
  id: string;
  name: string;
  type: ProviderType;
  base_url: string;
  api_key?: string;
  default_model?: string;
  is_enabled: boolean;
  priority: number;
  last_tested_at?: string;
  last_test_status?: ProviderStatus;
  last_test_error?: string;
  available_models?: string[];
}
