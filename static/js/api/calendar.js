import { state } from '../state.js';
import { addConsoleLog } from '../logger.js';
import { request } from './client.js';
import * as ui from '../ui.js';

export async function fetchCalendarItems() {
  try {
    const res = await request('/api/calendar');
    if (!res.ok) throw new Error('Falha ao buscar itens do calendário');
    state.calendarItems = await res.json();
    ui.renderCalendar();
  } catch (error) {
    addConsoleLog(`Erro ao carregar calendário: ${error.message}`, 'erro');
  }
}

export async function createCalendarItem(theme, scheduledDate, objective, cta, channel, isManual = false, manualContent = null, mediaId = null) {
  try {
    const res = await request('/api/calendar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        theme,
        scheduled_date: scheduledDate,
        objective,
        cta,
        channel,
        is_manual: isManual,
        manual_content: manualContent,
        media_id: mediaId ? parseInt(mediaId, 10) : null
      })
    });
    if (!res.ok) {
      const result = await res.json();
      throw new Error(result.detail || 'Erro ao agendar item.');
    }
    addConsoleLog('Item adicionado ao calendário editorial com sucesso.', 'sucesso');
    await fetchCalendarItems();
    return true;
  } catch (error) {
    addConsoleLog(`Erro ao criar agendamento: ${error.message}`, 'erro');
    return false;
  }
}

export async function updateCalendarItem(id, theme, scheduledDate, objective, cta, channel, isManual = false, manualContent = null, mediaId = null) {
  try {
    const res = await request(`/api/calendar/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        theme,
        scheduled_date: scheduledDate,
        objective,
        cta,
        channel,
        is_manual: isManual,
        manual_content: manualContent,
        media_id: mediaId ? parseInt(mediaId, 10) : null
      })
    });

    if (!res.ok) {
      const result = await res.json();
      throw new Error(result.detail || 'Erro ao atualizar item.');
    }
    addConsoleLog('Agendamento atualizado com sucesso.', 'sucesso');
    await fetchCalendarItems();
    return true;
  } catch (error) {
    addConsoleLog(`Erro ao atualizar agendamento: ${error.message}`, 'erro');
    return false;
  }
}

export async function rescheduleCalendarItem(item) {
  // SPEC-10: reagendar com um clique — amanhã, no mesmo horário. O backend
  // (PUT /api/calendar) recoloca um item "falhou" como "planejado" e limpa
  // o motivo da falha.
  const nextDate = new Date(item.scheduled_date);
  nextDate.setDate(nextDate.getDate() + 1);
  const ok = await updateCalendarItem(
    item.id,
    item.theme,
    nextDate.toISOString(),
    item.objective,
    item.cta,
    item.channel,
    item.is_manual,
    item.manual_content,
    item.media ? item.media.id : item.media_id
  );
  if (ok) {
    const timeStr = nextDate.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    ui.showToast(`Item reagendado para ${timeStr}.`, 'sucesso');
  } else {
    ui.showToast('Não consegui reagendar o item. Tente novamente.', 'erro');
  }
  return ok;
}

export async function deleteCalendarItem(id) {
  try {
    const res = await request(`/api/calendar/${id}`, {
      method: 'DELETE'
    });
    if (!res.ok) throw new Error('Falha ao remover item do calendário');
    addConsoleLog('Agendamento excluído.', 'sucesso');
    await fetchCalendarItems();
  } catch (error) {
    addConsoleLog(`Erro ao excluir agendamento: ${error.message}`, 'erro');
  }
}
