import { state } from '../state.js';
import { addConsoleLog } from '../logger.js';
import { request } from './client.js';
import * as ui from '../ui.js';

export async function fetchOnboardingStatus() {
  try {
    const res = await request('/api/onboarding/status');
    if (!res.ok) throw new Error('Falha ao buscar o progresso de onboarding');
    state.onboarding = await res.json();
    ui.renderOnboardingChecklist(state.onboarding);
  } catch (error) {
    addConsoleLog(`Erro ao carregar onboarding: ${error.message}`, 'erro');
  }
}

export async function dismissOnboarding() {
  try {
    const res = await request('/api/onboarding/dismiss', { method: 'POST' });
    if (!res.ok) throw new Error('Falha ao concluir o onboarding');
    state.onboarding = { steps: state.onboarding?.steps || {}, completed: true };
    ui.renderOnboardingChecklist(state.onboarding);
  } catch (error) {
    addConsoleLog(`Erro ao concluir onboarding: ${error.message}`, 'erro');
  }
}
