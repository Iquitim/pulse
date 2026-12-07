import { showToast } from '../logger.js';

export function updateConnectionBadge(elementId, status, label) {
  const element = document.getElementById(elementId);
  if (!element) return;
  
  element.className = `header-status-badge badge-${status}`;
  element.title = label;
  
  const indicator = status === 'online' ? '✓' : (status === 'loading' ? '·' : '○');
  element.innerHTML = `<span class="status-icon-indicator">${indicator}</span><span class="status-label">${label}</span>`;
}

export function formatCountdown(ms) {
  if (ms <= 0) return '00:00:00';
  const totalSecs = Math.floor(ms / 1000);
  const hours = Math.floor(totalSecs / 3600);
  const minutes = Math.floor((totalSecs % 3600) / 60);
  const seconds = totalSecs % 60;
  const pad = (num) => String(num).padStart(2, '0');
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
}

export function updateFrequencyEstimateText(hours) {
  const frequencyEstimate = document.getElementById('frequency-estimate');
  if (!frequencyEstimate) return;
  const val = parseInt(hours, 10);
  if (val === 1) {
    frequencyEstimate.textContent = 'O Pulse publicará cerca de 24 posts por dia.';
  } else if (val === 2) {
    frequencyEstimate.textContent = 'O Pulse publicará cerca de 12 posts por dia.';
  } else {
    const times = Math.round(24 / val);
    frequencyEstimate.textContent = `O Pulse publicará cerca de ${times} ${times === 1 ? 'post' : 'posts'} por dia.`;
  }
}

export function updateCharCounter(length, limit = 280) {
  const draftCharCounter = document.getElementById('draft-char-counter');
  if (!draftCharCounter) return;
  draftCharCounter.textContent = `${length}/${limit}`;

  // Verde < 80% do limite, amarelo >= 80%, vermelho acima do limite.
  const ratio = limit > 0 ? length / limit : 0;
  if (ratio <= 0.8) {
    draftCharCounter.className = 'char-badge limit-green';
  } else if (ratio <= 1) {
    draftCharCounter.className = 'char-badge limit-yellow';
  } else {
    draftCharCounter.className = 'char-badge limit-red';
  }
}

// SPEC-04: modal de confirmação genérico. Resolve true se o usuário
// confirmar, false se cancelar (ou fechar). Uso: ações irreversíveis.
export function showConfirmModal(title, message, confirmLabel = 'Confirmar') {
  return new Promise((resolve) => {
    const overlay = document.getElementById('confirm-modal');
    const titleEl = document.getElementById('confirm-modal-title');
    const messageEl = document.getElementById('confirm-modal-message');
    const okBtn = document.getElementById('btn-confirm-ok');
    const cancelBtn = document.getElementById('btn-confirm-cancel');
    if (!overlay || !okBtn || !cancelBtn) {
      resolve(window.confirm(`${title}\n\n${message}`));
      return;
    }
    if (titleEl) titleEl.textContent = title;
    if (messageEl) messageEl.textContent = message;
    okBtn.textContent = confirmLabel;
    overlay.classList.remove('hidden');
    okBtn.focus();

    const close = (value) => {
      overlay.classList.add('hidden');
      resolve(value);
    };
    okBtn.addEventListener('click', () => close(true), { once: true });
    cancelBtn.addEventListener('click', () => close(false), { once: true });
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) close(false);
    }, { once: true });
  });
}

export function syncPresetButtons(val) {
  document.querySelectorAll('.btn-preset').forEach(btn => {
    if (parseInt(btn.getAttribute('data-value'), 10) === parseInt(val, 10)) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });
}

export function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    const active = btn.getAttribute('data-tab') === tabId;
    btn.classList.toggle('active', active);
    if (active) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });

  document.querySelectorAll('.tab-panel').forEach(panel => {
    if (panel.id === `tab-${tabId}`) {
      panel.classList.add('active');
    } else {
      panel.classList.remove('active');
    }
  });

  localStorage.setItem('pulse_active_tab', tabId);
}

export function syncVisualSelector(selectId, groupClass) {
  const select = document.getElementById(selectId);
  if (!select) return;
  const cards = document.querySelectorAll(`.${groupClass} .channel-option-card`);
  cards.forEach(card => {
    if (card.getAttribute('data-value') === select.value) {
      card.classList.add('active');
    } else {
      card.classList.remove('active');
    }
  });
}

export { showToast };
