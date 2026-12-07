import { state } from '../state.js';
import { addConsoleLog } from '../logger.js';
import { saveDraftAutosave } from '../ui/editor.js';

// Helper custom fetch to automatically append headers and verify JWT sessions
export async function request(url, options = {}) {
  options.headers = options.headers || {};
  if (state.token) {
    options.headers['Authorization'] = `Bearer ${state.token}`;
  }
  
  const res = await fetch(url, options);
  if (res.status === 401) {
    logout();
    throw new Error('Sessão expirada. Faça login novamente.');
  }
  return res;
}

// Extrai a mensagem de erro de uma resposta da API (SPEC-06).
// O backend devolve `detail` como string ou como corpo estruturado
// `{code, message, next_step}` — a UI sempre mostra `message` e, quando
// houver, o `next_step`; nunca mostra stack trace nem detalhe interno.
export function extractErrorMessage(result, fallback = 'Erro inesperado. Tente novamente.') {
  if (!result) return fallback;
  const detail = result.detail;
  if (!detail) return result.message || fallback;
  if (typeof detail === 'string') return detail;
  if (typeof detail === 'object') {
    const message = detail.message || fallback;
    return detail.next_step ? `${message} ${detail.next_step}` : message;
  }
  return fallback;
}

// SPEC-08: decodifica o `exp` do JWT e registra o fim da sessão.
// O token é assinado pelo backend (60 min, sem refresh); o aviso de
// expiração é derivado daqui, sem chamada extra à API.
export function setSessionExpiry(token) {
  state.sessionWarningShown = false;
  state.sessionExpiresAt = null;
  if (!token) return;
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (payload.exp) {
      state.sessionExpiresAt = payload.exp * 1000;
    }
  } catch {
    // Token fora do formato esperado: o 401 do request() cobre a expiração.
    state.sessionExpiresAt = null;
  }
}

export function logout() {
  // SPEC-08: o rascunho em edição não se perde com o fim da sessão.
  saveDraftAutosave();
  localStorage.removeItem("pulse_token");
  state.token = null;
  state.sessionExpiresAt = null;
  state.sessionWarningShown = false;
  state.user = null;
  state.connectedAccounts = [];
  state.inviteCodes = [];
  state.usersList = [];
  state.calendarItems = [];
  state.activeCalendarItemId = null;
  
  // Update view classes
  document.getElementById("landing-page")?.classList.remove("hidden");
  document.getElementById("auth-container")?.classList.add("hidden");
  document.querySelector(".app-container")?.classList.add("hidden");
  
  // Reset fields
  const loginEmail = document.getElementById("login-email");
  const loginPass = document.getElementById("login-password");
  if (loginEmail) loginEmail.value = "";
  if (loginPass) loginPass.value = "";
  
  addConsoleLog('Sessão encerrada.', 'system');
}

export async function fetchPublicSettings() {
  try {
    const res = await fetch('/api/public-settings');
    if (!res.ok) {
      throw new Error('Não foi possível obter as configurações públicas.');
    }
    const data = await res.json();
    state.publicSettings = data;
    
    // Toggle public register option in UI
    const registerCta = document.getElementById('btn-landing-register');
    const heroRegisterCta = document.getElementById('btn-hero-start');
    if (registerCta) {
      if (data.allow_public_registration) {
        registerCta.classList.remove('hidden');
        if (heroRegisterCta) heroRegisterCta.textContent = 'Iniciar Agora';
      } else {
        registerCta.classList.add('hidden');
        if (heroRegisterCta) heroRegisterCta.textContent = 'Entrar no Painel';
      }
    }
    
    // Show/hide invite code field on register form
    const registerInviteField = document.getElementById('register-invite-field');
    const registerInviteInput = document.getElementById('register-invite-code');
    if (registerInviteField && registerInviteInput) {
      if (data.require_invite_code) {
        registerInviteField.classList.remove('hidden');
        registerInviteInput.required = true;
      } else {
        registerInviteField.classList.add('hidden');
        registerInviteInput.required = false;
      }
    }
  } catch (error) {
    addConsoleLog(`Erro ao obter configurações públicas: ${error.message}`, 'erro');
  }
}
