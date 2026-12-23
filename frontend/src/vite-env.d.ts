/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  readonly VITE_SUPABASE_URL?: string;
  readonly VITE_SUPABASE_ANON_KEY?: string;
  readonly VITE_OPERATOR_NAME?: string;
  readonly VITE_CONTACT_EMAIL?: string;
  readonly VITE_GRIEVANCE_OFFICER?: string;
  readonly VITE_JURISDICTION?: string;
  readonly VITE_LEGAL_DATE?: string;
}

interface Window {
  startInvestEdgeOnboarding?: () => void;
  resetInvestEdgeOnboarding?: () => void;
}
