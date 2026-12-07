import { state } from '../state.js';
import { updateCharCounter } from './common.js';

// Limites de reserva caso as capacidades ainda não tenham chegado do
// backend (SPEC-02 é a fonte única de verdade; isto é só fallback).
export const FALLBACK_LIMITS = { bluesky: 300, twitter: 280, threads: 500 };

export function getEditorChannel() {
  const select = document.getElementById('draft-channel');
  return select ? select.value : 'bluesky';
}

export function getChannelCapabilities(channel) {
  const caps = (state.capabilities && state.capabilities[channel]) || {};
  return {
    label: caps.label || channel,
    max_chars: caps.max_chars || FALLBACK_LIMITS[channel] || 280,
    supports_media: caps.supports_media === true,
  };
}

export function getChannelLimit(channel) {
  return getChannelCapabilities(channel).max_chars;
}

function getActiveCalendarItemMediaId() {
  if (!state.activeCalendarItemId || !state.calendarItems) return null;
  const item = state.calendarItems.find((i) => i.id === state.activeCalendarItemId);
  return item && item.media_id ? item.media_id : null;
}

export function updateMediaWarning() {
  const warning = document.getElementById('editor-media-warning');
  if (!warning) return;
  const channel = getEditorChannel();
  const caps = getChannelCapabilities(channel);
  const mediaId = getActiveCalendarItemMediaId();
  if (mediaId && !caps.supports_media) {
    warning.textContent = `⚠️ O ${caps.label} não publica imagens pelo Pulse ainda — só o texto será publicado.`;
    warning.classList.remove('hidden');
  } else {
    warning.classList.add('hidden');
  }
  return mediaId;
}

export function updatePreviewForNetwork() {
  const tag = document.getElementById('preview-network-tag');
  const handleEl = document.getElementById('preview-handle');
  const channel = getEditorChannel();
  const caps = getChannelCapabilities(channel);
  if (tag) {
    tag.textContent = caps.supports_media
      ? `Prévia — ${caps.label}`
      : `Prévia — ${caps.label} (só texto)`;
  }
  if (handleEl) {
    const account = (state.connectedAccounts || []).find((a) => a.platform === channel);
    handleEl.textContent = account && account.account_handle
      ? account.account_handle.startsWith('@') ? account.account_handle : `@${account.account_handle}`
      : '@usuario';
  }
}

export function updateShortenButton() {
  const btn = document.getElementById('btn-shorten-to-fit');
  const textarea = document.getElementById('draft-text');
  if (!btn || !textarea) return;
  const channel = getEditorChannel();
  const caps = getChannelCapabilities(channel);
  const over = textarea.value.length > caps.max_chars;
  btn.classList.toggle('hidden', !over);
  if (over) {
    btn.textContent = `Encurtar para caber no ${caps.label}`;
  }
}

// SPEC-04: aplica o estado do editor à rede selecionada — contador e
// maxlength dinâmicos, preview fiel, aviso de mídia e botão de encurtar.
export function applyEditorNetwork() {
  const textarea = document.getElementById('draft-text');
  const channel = getEditorChannel();
  const caps = getChannelCapabilities(channel);
  if (textarea) {
    textarea.maxLength = caps.max_chars;
    updateCharCounter(textarea.value.length, caps.max_chars);
  }
  updatePreviewForNetwork();
  updateMediaWarning();
  updateShortenButton();
}

// SPEC-04/08: rascunho salvo automaticamente (debounce) para não perder
// o texto se a sessão expirar ou a página recarregar.
const AUTOSAVE_KEY = 'pulse_draft_autosave';
let autosaveTimer = null;

export function scheduleDraftAutosave() {
  if (autosaveTimer) clearTimeout(autosaveTimer);
  autosaveTimer = setTimeout(saveDraftAutosave, 800);
}

export function saveDraftAutosave() {
  const textarea = document.getElementById('draft-text');
  if (!textarea) return;
  const text = textarea.value;
  if (!text.trim()) {
    localStorage.removeItem(AUTOSAVE_KEY);
    return;
  }
  try {
    localStorage.setItem(AUTOSAVE_KEY, JSON.stringify({
      text,
      channel: getEditorChannel(),
      theme: document.getElementById('draft-theme-select')?.value || null,
      saved_at: new Date().toISOString(),
    }));
  } catch (e) {
    // localStorage cheio/indisponível: o rascunho não é crítico.
  }
}

export function restoreDraftAutosave() {
  const textarea = document.getElementById('draft-text');
  if (!textarea || textarea.value.trim()) return;
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem(AUTOSAVE_KEY) || 'null');
  } catch (e) {
    return;
  }
  if (!saved || !saved.text) return;
  textarea.value = saved.text;
  const select = document.getElementById('draft-channel');
  if (select && saved.channel) {
    select.value = saved.channel;
  }
  const previewContent = document.getElementById('preview-content');
  if (previewContent) previewContent.textContent = saved.text;
  const btnPublishDraft = document.getElementById('btn-publish-draft');
  if (btnPublishDraft) btnPublishDraft.disabled = false;
  applyEditorNetwork();
}

export function clearDraftAutosave() {
  localStorage.removeItem(AUTOSAVE_KEY);
}

export function updateCalendarActiveIndicator() {
  const indicator = document.getElementById('calendar-active-indicator');
  if (indicator) {
    if (state.activeCalendarItemId) {
      indicator.classList.remove('hidden');
      indicator.title = "A publicação gerada será associada a este agendamento do calendário.";
    } else {
      indicator.classList.add('hidden');
    }
  }
}

export function updateDraftActiveIndicator() {
  const indicator = document.getElementById('draft-active-indicator');
  if (indicator) {
    if (state.activeDraftId) {
      indicator.classList.remove('hidden');
      indicator.title = "A publicação gerada substituirá o rascunho original.";
    } else {
      indicator.classList.add('hidden');
    }
  }
}

export function renderQualityAnalysis(analysis) {
  const loading = document.getElementById("quality-loading");
  const container = document.getElementById("quality-analysis-container");
  
  if (loading) loading.classList.add("hidden");
  if (!container) return;
  
  container.classList.remove("hidden");
  
  // Set overall score
  const overallScoreEl = document.getElementById("quality-overall-score");
  if (overallScoreEl) {
    overallScoreEl.textContent = analysis.score_geral || 0;
    const score = analysis.score_geral || 0;
    if (score >= 80) {
      overallScoreEl.style.borderColor = "var(--color-success)";
      overallScoreEl.style.color = "var(--color-success)";
    } else if (score >= 50) {
      overallScoreEl.style.borderColor = "var(--color-accent)";
      overallScoreEl.style.color = "var(--color-accent)";
    } else {
      overallScoreEl.style.borderColor = "var(--color-danger)";
      overallScoreEl.style.color = "var(--color-danger)";
    }
  }
  
  // Set overall label
  const overallLabelEl = document.getElementById("quality-overall-label");
  if (overallLabelEl) {
    const score = analysis.score_geral || 0;
    if (score >= 80) {
      overallLabelEl.textContent = "Excelente Qualidade";
      overallLabelEl.style.color = "var(--color-success)";
    } else if (score >= 60) {
      overallLabelEl.textContent = "Boa Qualidade";
      overallLabelEl.style.color = "var(--text-primary)";
    } else if (score >= 40) {
      overallLabelEl.textContent = "Qualidade Aceitável";
      overallLabelEl.style.color = "var(--text-secondary)";
    } else {
      overallLabelEl.textContent = "Qualidade Ruim";
      overallLabelEl.style.color = "var(--color-danger)";
    }
  }
  
  // Helper to update criteria progress
  const updateCriteria = (id, value, isLowBetter = false) => {
    const scoreEl = document.getElementById(`score-${id}`);
    const progressEl = document.getElementById(`progress-${id}`);
    if (scoreEl) scoreEl.textContent = `${value}%`;
    if (progressEl) {
      progressEl.style.width = `${value}%`;
      if (isLowBetter) {
        if (value < 30) {
          progressEl.style.backgroundColor = "var(--color-success)";
        } else if (value < 60) {
          progressEl.style.backgroundColor = "var(--color-warning)";
        } else {
          progressEl.style.backgroundColor = "var(--color-danger)";
        }
      } else {
        if (value >= 80) {
          progressEl.style.backgroundColor = "var(--color-success)";
        } else if (value >= 50) {
          progressEl.style.backgroundColor = "var(--color-accent)";
        } else {
          progressEl.style.backgroundColor = "var(--color-danger)";
        }
      }
    }
  };
  
  updateCriteria("clareza", analysis.clareza || 0);
  updateCriteria("gancho", analysis.gancho || 0);
  updateCriteria("especificidade", analysis.especificidade || 0);
  updateCriteria("generico", analysis.generico || 0, true);
  
  // Suggestions
  const suggestionsEl = document.getElementById("quality-suggestions");
  if (suggestionsEl) {
    suggestionsEl.innerHTML = "";
    const suggestions = analysis.sugestoes || [];
    if (suggestions.length === 0) {
      suggestionsEl.innerHTML = "<li style='list-style-type: none; margin-left: -1rem; color: var(--color-success); font-weight: 500;'>✨ Nenhuma sugestão! O post está perfeito.</li>";
    } else {
      suggestions.forEach(sug => {
        const li = document.createElement("li");
        li.textContent = sug;
        suggestionsEl.appendChild(li);
      });
    }
  }
}
