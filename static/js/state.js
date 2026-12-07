// Shared global state for the application
export const state = {
  token: localStorage.getItem("pulse_token") || null,
  user: null, // { email, role, plan_tier }
  networkCapabilities: {}, // GET /api/social/capabilities (SPEC-02/04)
  sessionExpiresAt: null, // epoch ms do fim da sessão JWT (SPEC-08)
  sessionWarningShown: false, // aviso de expiração já exibido nesta sessão (SPEC-08)
  llmServers: [],
  connectedAccounts: [],
  inviteCodes: [],
  usersList: [],
  appConfig: {
    themes: [],
    tone: 'informativo',
    interval_hours: 6,
    is_active: false,
    system_prompt: '',
    persona_description: '',
    requires_approval: false
  },
  connectionStatus: {
    gemini: 'loading',
    bsky: 'loading',
    scheduler: 'loading',
    scheduler_msg: 'Verificando...'
  },
  postHistory: [],
  auditLogs: [],
  countdownInterval: null,
  nextPostTime: null,
  currentDraftTheme: 'Geral',
  calendarItems: [],
  activeCalendarItemId: null,
  activeDraftId: null,
  calendarYear: new Date().getFullYear(),
  publicSettings: {
    allow_public_registration: true,
    require_invite_code: false
  },
  ideas: [],
  onboarding: null,
  activeLibrarySubTab: 'history',
  currentIdeaText: null,
  qualityAnalysis: null,
  metricsInsights: null,
  metricsUpdatedAt: null,
  // Capacidades por rede (SPEC-02): { platform: {label, max_chars, supports_media} }
  capabilities: {},
  // Onboarding guiado (SPEC-05): { steps: {...}, completed: bool }
  onboarding: null,
  ollamaStatus: { status: 'loading', type: 'none', embedded_installed: false },
  ollamaDiagnostic: null,
  ollamaPullProgress: {}
};

