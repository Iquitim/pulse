import { state } from '../state.js';
import { syncVisualSelector } from './common.js';

export function openCalendarFormForDate(year, month, day) {
  const calendarItemForm = document.getElementById('calendar-item-form');
  const calendarFormModal = document.getElementById('calendar-form-modal');
  const calendarFormTitle = document.getElementById('calendar-form-title');
  const calendarFormSubmitText = document.getElementById('calendar-form-submit-text');
  
  if (calendarItemForm) {
    calendarItemForm.reset();
    syncVisualSelector('calendar-channel', 'calendar-channel-selector');
    const manualSwitch = document.getElementById('calendar-is-manual');
    if (manualSwitch) {
      manualSwitch.checked = false;
      manualSwitch.dispatchEvent(new Event('change'));
    }
  }
  document.getElementById('calendar-item-id').value = '';
  if (calendarFormTitle) calendarFormTitle.textContent = "Agendar Nova Postagem";
  if (calendarFormSubmitText) calendarFormSubmitText.textContent = "Salvar Agendamento";
  
  const displayDateInput = document.getElementById('calendar-date-display');
  const timeInput = document.getElementById('calendar-scheduled-time');
  if (displayDateInput && timeInput) {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const min = String(now.getMinutes()).padStart(2, '0');
    const mm = String(month).padStart(2, '0');
    const dd = String(day).padStart(2, '0');
    displayDateInput.value = `${year}-${mm}-${dd}`;
    displayDateInput.disabled = true;
    displayDateInput.style.opacity = "0.7";
    displayDateInput.style.cursor = "not-allowed";
    timeInput.value = `${hh}:${min}`;
  }
  
  if (calendarFormModal) calendarFormModal.classList.remove('hidden');
}

export function renderCalendar() {
  const year = state.calendarYear || new Date().getFullYear();
  const yearDisplay = document.getElementById('calendar-year-display');
  if (yearDisplay) yearDisplay.textContent = year;

  // SPEC-05: estado vazio orienta — sem itens, mostrar a dica de agendar.
  const emptyHint = document.getElementById('calendar-empty-hint');
  if (emptyHint) {
    emptyHint.classList.toggle('hidden', (state.calendarItems || []).length > 0);
    emptyHint.textContent = document.getElementById('scheduling_mode')?.value === 'personalizado'
      ? 'Nada agendado. Escolha uma data ou clique em Agendar post.'
      : 'Nenhum post agendado por data.';
  }

  // Get today's date at midnight for comparison
  const today = new Date();
  today.setHours(0, 0, 0, 0);

  // Render header weekdays (Seg to Dom repeated 6 times = 42 columns)
  const headerRow = document.getElementById('calendar-header-weekdays');
  if (headerRow) {
    headerRow.innerHTML = '';
    
    // First cell (sticky) is the top-left corner label
    const thMonth = document.createElement('th');
    thMonth.className = 'month-header-cell';
    thMonth.style.height = '40px';
    thMonth.textContent = 'Mês';
    headerRow.appendChild(thMonth);
    
    const weekDays = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];
    for (let i = 0; i < 42; i++) {
      const th = document.createElement('th');
      th.className = 'weekday-header-cell';
      th.textContent = weekDays[i % 7];
      headerRow.appendChild(th);
    }
  }

  const tbody = document.getElementById('calendar-board-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';

  const monthNames = [
    'Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun',
    'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'
  ];

  const eventsByDay = new Map();
  for (const item of state.calendarItems) {
    const date = new Date(item.scheduled_date);
    if (date.getFullYear() !== year) continue;
    const key = date.getMonth() * 32 + date.getDate();
    if (!eventsByDay.has(key)) eventsByDay.set(key, []);
    eventsByDay.get(key).push({ item, date });
  }

  for (let m = 0; m < 12; m++) {
    const tr = document.createElement('tr');
    
    // Month label cell (sticky left)
    const tdMonth = document.createElement('td');
    tdMonth.className = 'month-header-cell';
    tdMonth.textContent = monthNames[m];
    tr.appendChild(tdMonth);
    
    // Calculate start offset (0 = Mon, 1 = Tue, ..., 6 = Sun)
    const firstDay = new Date(year, m, 1);
    const startOffset = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, m + 1, 0).getDate();
    
    for (let col = 0; col < 42; col++) {
      const td = document.createElement('td');
      
      if (col < startOffset || col >= startOffset + daysInMonth) {
        td.className = 'calendar-board-cell cell-disabled';
      } else {
        const dayNum = col - startOffset + 1;
        const cellDate = new Date(year, m, dayNum);
        
        td.className = 'calendar-board-cell';
        if (cellDate < today) {
          td.classList.add('cell-past');
        }
        
        td.setAttribute('data-year', year);
        td.setAttribute('data-month', m + 1);
        td.setAttribute('data-day', dayNum);
        
        // Corner day label
        const dayLabel = document.createElement('div');
        dayLabel.className = 'cell-day-number';
        dayLabel.textContent = dayNum;
        td.appendChild(dayLabel);
        
        const cellEvents = eventsByDay.get(m * 32 + dayNum) || [];
        cellEvents.sort((a, b) => a.date - b.date);

        // Render events
        if (cellEvents.length > 0) {
          const notesContainer = document.createElement('div');
          notesContainer.className = 'cell-notes-container';
          
          cellEvents.forEach(({item, date: itemDate}) => {
            const timeStr = itemDate.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
            
            const note = document.createElement('div');
            note.className = `calendar-sticky-note ${item.channel}`;
            note.setAttribute('data-id', item.id);
            
            const status = ['planejado', 'em_producao', 'publicado', 'falhou'].includes(item.status)
              ? item.status
              : 'desconhecido';
            const statusDotClass = `status-${status}`;

            let actionBtnHtml = '';
            if (item.status === 'planejado') {
              actionBtnHtml = `
                <button type="button" class="btn-sticky-action btn-produce-calendar" data-id="${item.id}" title="Produzir Rascunho" aria-label="Produzir rascunho"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 4H5v16h14v-8M15 7l3-3 3 3-8 8-4 1 1-4z"/></svg></button>
              `;
            }
            // SPEC-10: item que falhou mostra o motivo e pode ser
            // reagendado com um clique (amanhã, no mesmo horário).
            if (item.status === 'falhou') {
              actionBtnHtml += `
                <button type="button" class="btn-sticky-action btn-reschedule-calendar" data-id="${item.id}" title="Reagendar para amanhã no mesmo horário" aria-label="Reagendar para amanhã no mesmo horário"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M3 12a9 9 0 1 1 2.5 6M3 5v7h7"/></svg></button>
              `;
            }

            note.innerHTML = `
              <div class="sticky-time">
                <span>${timeStr}</span>
                <span class="sticky-status-dot ${statusDotClass}" title="${status}"></span>
              </div>
              <div class="sticky-theme"></div>
              <div class="sticky-actions">
                ${actionBtnHtml}
                <button type="button" class="btn-sticky-action btn-edit-calendar" data-id="${item.id}" title="Editar" aria-label="Editar agendamento"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 20h9M16 4l4 4L9 19l-5 1 1-5z"/></svg></button>
                <button type="button" class="btn-sticky-action btn-delete-calendar" data-id="${item.id}" title="Excluir" aria-label="Excluir agendamento"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5"/></svg></button>
              </div>
            `;
            
            const theme = note.querySelector('.sticky-theme');
            theme.textContent = item.theme;
            theme.title = item.theme;
            if (status === 'falhou' && item.failure_reason) {
              const failure = document.createElement('div');
              failure.className = 'sticky-failure';
              failure.title = item.failure_reason;
              failure.textContent = `Falhou — ${item.failure_reason}`;
              theme.after(failure);
            }
            notesContainer.appendChild(note);
          });
          td.appendChild(notesContainer);
        }
      }
      
      tr.appendChild(td);
    }
    
    tbody.appendChild(tr);
  }
}
