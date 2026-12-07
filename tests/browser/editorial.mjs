import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';

const base = process.env.PULSE_TEST_URL || 'http://127.0.0.1:18765';
assert.equal(new URL(base).hostname, '127.0.0.1', 'Use apenas uma instância local descartável.');
const { chromium } = await import(process.env.PULSE_PLAYWRIGHT_MODULE || 'playwright');
const shell = process.env.PULSE_CHROMIUM_PATH;
const browser = await chromium.launch(shell ? { executablePath: shell, headless: true } : { headless: true });
const errors = [];
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 850 } });
  await page.route('**/*', (route) => route.request().url().startsWith(base + '/') ? route.continue() : route.abort());
  page.on('pageerror', (error) => errors.push(error.message));
  const requests = [];
  page.on('request', (request) => requests.push(new URL(request.url()).pathname));
  const email = `pulse-test-${randomUUID()}@example.org`;
  const password = randomUUID();
  const tab = (name) => page.locator(`.tab-btn[data-tab="${name}"]`);
  const expectTab = async (name) => {
    assert.equal(await page.locator('.tab-panel.active').getAttribute('id'), `tab-${name}`);
    assert.equal(await tab(name).getAttribute('aria-current'), 'page');
    assert.equal(await page.locator(`#tab-${name}`).isVisible(), true);
  };

  await page.goto(base, { waitUntil: 'domcontentloaded' });
  assert.equal(await page.locator('.landing-hero h1').textContent(), 'Planeje, escreva e publique');
  await page.locator('#btn-landing-register').click();
  await page.locator('#register-email').fill(email);
  await page.locator('#register-password').fill(password);
  await page.locator('#register-form button[type=submit]').click();
  await tab('calendar').waitFor({ state: 'visible', timeout: 8000 });
  await expectTab('calendar');
  await page.locator('#calendar-board-tbody tr').first().waitFor({state:'attached'});
  assert.equal(await page.locator('#btn-open-calendar-form').isVisible(), false);
  assert.equal(await page.locator('#calendar-custom-view').isVisible(), true);
  assert.equal(await page.locator('.metrics-container').isVisible(), false);
  if (process.env.PULSE_SCREENSHOTS) await page.screenshot({ path: process.env.PULSE_SCREENSHOTS + '/calendario.png', animations: 'disabled' });

  await page.getByRole('button', { name: 'Novo post', exact: true }).click();
  await expectTab('editor');
  const draft = page.locator('#draft-text');
  assert.equal(await draft.evaluate((el) => el === document.activeElement), true);
  const content = 'Rascunho de teste ✨';
  await draft.fill(content);
  await page.locator('.draft-channel-selector [data-value="threads"]').click();
  assert.equal(await draft.getAttribute('maxlength'), '500');
  assert.equal(await page.locator('#preview-content').textContent(), content);
  await page.waitForFunction((text) => localStorage.getItem('pulse_draft_autosave')?.includes(text), content);

  for (const name of ['library', 'dashboard', 'config', 'instructions', 'calendar']) {
    await tab(name).click();
    await expectTab(name);
  }
  await tab('library').click();
  await page.locator('.sub-tab-btn[data-subtab=ideas]').click();
  await tab('calendar').click();
  await page.getByRole('button', { name: 'Rascunhos', exact: true }).click();
  await expectTab('library');
  assert.equal(await page.locator('#subpanel-history').isVisible(), true);

  const statusOnReload = page.waitForResponse(response => new URL(response.url()).pathname === '/api/status');
  await page.reload({ waitUntil: 'domcontentloaded' });
  await statusOnReload;
  await tab('calendar').waitFor({ state: 'visible', timeout: 8000 });
  await expectTab('calendar');
  assert.equal(requests.filter(path => path === '/api/metrics/insights').length, 0);
  const providerChecks = requests.filter(path => path === '/api/status').length;
  await page.waitForRequest(request => new URL(request.url()).pathname === '/api/status/scheduler', {timeout: 20000});
  assert.equal(requests.filter(path => path === '/api/status').length, providerChecks);
  await tab('dashboard').click();
  await expectTab('dashboard');
  const insights = page.waitForRequest(request => new URL(request.url()).pathname === '/api/metrics/insights');
  await page.locator('#btn-refresh-insights').click();
  await insights;
  await tab('calendar').click();
  await expectTab('calendar');
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.getByRole('button', { name: 'Novo post', exact: true }).isVisible(), true);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  if (process.env.PULSE_SCREENSHOTS) await page.screenshot({ path: process.env.PULSE_SCREENSHOTS + '/calendario-celular.png', animations: 'disabled' });
  await page.getByRole('button', { name: 'Novo post', exact: true }).click();
  await expectTab('editor');
  assert.equal(await draft.inputValue(), content);
  assert.deepEqual(errors, []);
  console.log('Pulse: cadastro, seis abas, calendário, atalhos, canais, rascunho intacto e layout de celular OK.');
} finally {
  await browser.close();
}
