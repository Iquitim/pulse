import { state } from '../state.js';
import { switchTab } from './common.js';

// SPEC-05: checklist de primeiros passos. Cada passo concluído some da
// lista de pendências; quando todos estão prontos, celebra e some.
const ONBOARDING_STEPS = [
  { key: 'llm_connected', label: 'Conectar um servidor de IA (Gemini ou Ollama)', tab: 'config', action: 'Testar conexão' },
  { key: 'social_connected', label: 'Conectar uma rede social', tab: 'config', action: 'Conectar' },
  { key: 'has_theme', label: 'Cadastrar ao menos 1 tema e escolher o tom', tab: 'config', action: 'Configurar temas' },
  { key: 'first_draft', label: 'Gerar o primeiro rascunho', tab: 'editor', action: 'Ir para o Editor' },
  { key: 'first_published', label: 'Publicar ou agendar o primeiro post', tab: 'editor', action: 'Ir para o Editor' },
];

export function renderOnboardingChecklist(onboarding) {
  const card = document.getElementById('onboarding-card');
  const list = document.getElementById('onboarding-steps');
  const celebration = document.getElementById('onboarding-celebration');
  if (!card || !list) return;
  if (!onboarding || onboarding.completed) {
    card.classList.add('hidden');
    return;
  }

  const steps = onboarding.steps || {};
  const pending = ONBOARDING_STEPS.filter((s) => !steps[s.key]);
  const done = ONBOARDING_STEPS.filter((s) => steps[s.key]);

  card.classList.remove('hidden');
  list.innerHTML = '';

  done.forEach((step) => {
    const li = document.createElement('li');
    li.style.cssText = 'display: flex; align-items: center; gap: 0.5rem; font-size: 0.8rem; color: var(--text-muted);';
    li.innerHTML = `<span style="color: var(--color-success); font-weight: 700;">✓</span><span style="text-decoration: line-through;">${step.label}</span>`;
    list.appendChild(li);
  });

  pending.forEach((step) => {
    const li = document.createElement('li');
    li.style.cssText = 'display: flex; align-items: center; gap: 0.5rem; font-size: 0.8rem;';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn-text-action compact';
    btn.textContent = step.action;
    btn.style.cssText = 'color: var(--color-accent); font-weight: 600; white-space: nowrap;';
    btn.addEventListener('click', () => switchTab(step.tab));
    const label = document.createElement('span');
    label.textContent = step.label;
    const mark = document.createElement('span');
    mark.textContent = '○';
    mark.style.color = 'var(--text-muted)';
    li.append(mark, label, btn);
    list.appendChild(li);
  });

  if (celebration) {
    celebration.classList.toggle('hidden', pending.length > 0);
    const dismissBtn = document.getElementById('btn-dismiss-onboarding');
    if (dismissBtn && !dismissBtn.dataset.wired) {
      dismissBtn.dataset.wired = '1';
      dismissBtn.addEventListener('click', () => {
        import('../api.js').then((api) => api.dismissOnboarding());
      });
    }
  }

  const tutorialBtn = document.getElementById('btn-onboarding-tutorial');
  if (tutorialBtn && !tutorialBtn.dataset.wired) {
    tutorialBtn.dataset.wired = '1';
    tutorialBtn.addEventListener('click', () => switchTab('instructions'));
  }
}

export function updateMetrics() {
  const totalThemes = state.appConfig.themes.length;
  const metricThemesCount = document.getElementById('metric-themes-count');
  if (metricThemesCount) metricThemesCount.textContent = totalThemes;
  
  const themesCountBadge = document.getElementById('themes-count-badge');
  if (themesCountBadge) themesCountBadge.textContent = `${totalThemes} ${totalThemes === 1 ? 'tema' : 'temas'}`;
  
  const statusText = state.appConfig.is_active ? 'Ativo' : 'Inativo';
  const statusEl = document.getElementById('metric-status');
  if (statusEl) {
    statusEl.textContent = statusText;
    statusEl.className = `metric-value ${state.appConfig.is_active ? 'color-accent' : 'text-muted'}`;
  }
  
  const successPosts = state.postHistory.filter(p => p.status === 'success');
  const totalPosts = state.postHistory.filter(p => p.status === 'success' || p.status === 'failed');
  
  const successRateEl = document.getElementById('metric-success-rate');
  if (successRateEl) {
    if (totalPosts.length === 0) {
      // SPEC-06: sem posts, não exibir "100%" como se fosse dado real.
      successRateEl.textContent = '--%';
    } else {
      const percentage = Math.round((successPosts.length / totalPosts.length) * 100);
      successRateEl.textContent = `${percentage}%`;
    }
  }
  
  const now = new Date();
  const oneDayAgo = now.getTime() - 24 * 3600 * 1000;
  const postsToday = successPosts.filter(p => {
    const pDate = new Date(p.timestamp);
    return pDate.getTime() > oneDayAgo;
  }).length;
  
  const metricPostedToday = document.getElementById('metric-posted-today');
  if (metricPostedToday) metricPostedToday.textContent = postsToday;
  
  let totalLikes = 0;
  let totalReposts = 0;
  let totalReplies = 0;
  
  successPosts.forEach(p => {
    totalLikes += (p.likes || 0);
    totalReposts += (p.reposts || 0);
    totalReplies += (p.replies || 0);
  });
  
  const totalInteractions = totalLikes + totalReposts + totalReplies;
  
  const totalInteractionsEl = document.getElementById('metric-total-interactions');
  const interactionsDescEl = document.getElementById('metric-interactions-desc');
  
  // SPEC-06: sem posts publicados, não exibir zero como dado real.
  if (totalInteractionsEl) totalInteractionsEl.textContent = successPosts.length === 0 ? '—' : totalInteractions;
  if (interactionsDescEl) {
    if (successPosts.length === 0) {
      interactionsDescEl.textContent = 'Sem dados ainda — publique para ver insights';
    } else {
      interactionsDescEl.textContent = `${totalLikes} ${totalLikes === 1 ? 'curtida' : 'curtidas'} · ${totalReposts} repost${totalReposts === 1 ? '' : 's'} · ${totalReplies} ${totalReplies === 1 ? 'resposta' : 'respostas'}`;
    }
  }

  // SPEC-06: números sempre acompanhados da data da última atualização.
  const updatedAtEl = document.getElementById('metrics-updated-at');
  if (updatedAtEl) {
    if (state.metricsUpdatedAt) {
      const when = new Date(state.metricsUpdatedAt);
      updatedAtEl.textContent = `Atualizado às ${when.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}`;
    } else {
      updatedAtEl.textContent = 'As métricas são atualizadas quando você abre esta aba.';
    }
  }
}

export function updateMetricsUpdatedAt() {
  const el = document.getElementById('metrics-updated-at');
  if (!el) return;
  if (state.metricsUpdatedAt) {
    const time = new Date(state.metricsUpdatedAt).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    el.textContent = `Métricas atualizadas às ${time}.`;
  } else {
    el.textContent = 'As métricas são atualizadas quando você abre esta aba.';
  }
}

export function updateQueueList() {
  const queueList = document.getElementById('queue-list');
  if (!queueList) return;

  // SPEC-05: estado vazio do Overview orienta o primeiro post.
  const emptyState = document.getElementById('overview-empty-state');
  if (emptyState) {
    emptyState.classList.toggle('hidden', state.postHistory.length > 0);
  }

  queueList.innerHTML = '';
  
  const isActive = document.getElementById('is_active')?.checked;
  const isApprovalRequired = document.getElementById('requires_approval')?.checked;
  const intervalHoursInput = document.getElementById('interval_hours');
  const intervalHours = intervalHoursInput ? parseInt(intervalHoursInput.value, 10) : 6;
  
  if (!isActive) {
    queueList.innerHTML = '<div style="color: var(--text-muted); font-size: 0.725rem; text-align: center; padding: 0.8rem 0;">Agendador inativo. Fila vazia.</div>';
    return;
  }
  
  let nextRun = state.nextPostTime ? new Date(state.nextPostTime) : new Date(new Date().getTime() + intervalHours * 3600000);
  
  for (let i = 0; i < 3; i++) {
    const itemTime = new Date(nextRun.getTime() + i * intervalHours * 3600000);
    const timeStr = itemTime.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    
    let predictedTheme = 'Aleatório';
    if (state.appConfig.themes.length > 0) {
      predictedTheme = state.appConfig.themes[i % state.appConfig.themes.length];
    }
    
    const queueItem = document.createElement('div');
    const itemType = isApprovalRequired ? 'draft' : (i === 0 ? 'active' : 'pending');
    queueItem.className = `queue-item ${itemType === 'active' ? 'active' : (itemType === 'draft' ? 'draft' : '')}`;
    queueItem.innerHTML = `
      <div>
        <span class="queue-time">${timeStr}</span>
        <span style="color: var(--text-muted); margin: 0 0.25rem;">·</span>
        <span class="queue-theme">${predictedTheme}</span>
      </div>
      <span class="queue-status">${isApprovalRequired ? 'Gerará Rascunho' : (i === 0 ? 'Aguardando' : 'Agendado')}</span>
    `;
    queueList.appendChild(queueItem);
  }
}

export function renderAuditLogs() {
  const tbody = document.getElementById('user-activities-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';
 
  if (!state.auditLogs || state.auditLogs.length === 0) {
    tbody.innerHTML = '<tr><td colspan="3" style="text-align: center; color: var(--text-muted); padding: 12px;">Nenhuma atividade recente encontrada.</td></tr>';
    return;
  }
 
  state.auditLogs.forEach(log => {
    const tr = document.createElement('tr');
    
    let formattedDate = log.timestamp;
    try {
      const dt = new Date(log.timestamp);
      formattedDate = dt.toLocaleString('pt-BR');
    } catch (e) {}
 
    tr.innerHTML = `
      <td style="color: var(--text-muted); font-size: 0.75rem; white-space: nowrap; padding: 6px 12px;">${formattedDate}</td>
      <td style="font-weight: 600; color: var(--color-accent); font-size: 0.75rem; padding: 6px 12px;">${log.action}</td>
      <td style="color: var(--text-secondary); font-size: 0.75rem; padding: 6px 12px;">${log.details || ''}</td>
    `;
    tbody.appendChild(tr);
  });
}
