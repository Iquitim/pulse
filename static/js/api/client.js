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

// SPEC-06: normaliza o `detail` de uma resposta de erro para exibição.
// Aceita string (legado) ou o corpo estruturado {code, message, next_step}
// do backend e devolve sempre uma mensagem legível.
export function formatApiError(detail) {
  if (detail && typeof detail === 'object') {
    const message = detail.message || 'Ocorreu um erro.';
    return detail.next_step ? `${message} ${detail.next_step}` : message;
  }
  return String(detail || 'Ocorreu um erro.');
}

// SPEC-08: aviso de expiração de sessão (JWT de 60 min, sem refresh).
// Aviso 10 min antes do vencimento; o rascunho é salvo antes de tudo,
// para nada se perder — nem no logout.
const SESSION_WARNING_BEFORE_MS = 10 * 60 * 1000;
let sessionWarningTimer = null;
let sessionExpiryTimer = null;

export function decodeTokenExpiry(token) {
  try {
    const payloadPart = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(payloadPart));
    return payload.exp ? payload.exp * 1000 : null;
  } catch (e) {
    return null;
  }
}

export function startSessionWatchdog() {
  stopSessionWatchdog();
  const expMs = state.token ? decodeTokenExpiry(state.token) : null;
  if (!expMs) return;
  const warnIn = expMs - Date.now() - SESSION_WARNING_BEFORE_MS;
  if (warnIn <= 0) {
    showSessionWarning();
    return;
  }
  sessionWarningTimer = setTimeout(showSessionWarning, warnIn);
  sessionExpiryTimer = setTimeout(hideSessionWarning, expMs - Date.now());
}

export function stopSessionWatchdog() {
  if (sessionWarningTimer) clearTimeout(sessionWarningTimer);
  if (sessionExpiryTimer) clearTimeout(sessionExpiryTimer);
  sessionWarningTimer = null;
  sessionExpiryTimer = null;
}

export function showSessionWarning() {
  // Salva o rascunho antes de qualquer coisa: o trabalho não se perde.
  import('../ui/editor.js').then((m) => m.saveDraftAutosave()).catch(() => {});
  const banner = document.getElementById('session-warning-banner');
  if (banner) banner.classList.remove('hidden');
  addConsoleLog('Sua sessão expira em 10 minutos — rascunho salvo automaticamente.', 'alerta');
}

export function hideSessionWarning() {
  document.getElementById('session-warning-banner')?.classList.add('hidden');
}

export function logout() {
  // SPEC-08: o rascunho em edição sobrevive ao logout (e ao re-login).
  import('../ui/editor.js').then((m) => m.saveDraftAutosave()).catch(() => {});
  stopSessionWatchdog();
  hideSessionWarning();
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
