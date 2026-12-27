import { test, expect, request } from '@playwright/test';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import { waitForArgoApplication, selectKargoFreightAndPromote } from './portal-readiness';

test('waits for the namespaced Argo CD application using the browser session', async () => {
  let requests = 0;
  let receivedCookie = '';
  let receivedPath = '';
  const server = createServer((req, res) => {
    receivedCookie = req.headers.cookie ?? '';
    receivedPath = req.url ?? '';
    requests++;
    res.writeHead(requests < 3 ? 403 : 200, { 'Content-Type': 'application/json' });
    res.end('{}');
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  const context = await request.newContext({ storageState: {
    cookies: [{ name: 'argocd.token', value: 'test-session', domain: '127.0.0.1',
      path: '/', expires: -1, httpOnly: true, secure: false, sameSite: 'Lax' }],
    origins: [],
  } });
  try {
    await waitForArgoApplication(context, origin, 'adn-kubrix', 'demo-app');
    expect(requests).toBe(3);
    expect(receivedPath).toBe('/api/v1/applications/demo-app?appNamespace=adn-kubrix');
    expect(receivedCookie).toBe('argocd.token=test-session');
  } finally {
    await context.dispose();
    await new Promise<void>((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  }
});

test('waits for the first Freight Select button to finish loading', async ({ page }) => {
  await page.setContent(`
    <button class="ant-btn-loading" id="first">Select</button>
    <button id="second">Select</button>
    <script>
      const first = document.getElementById('first');
      const second = document.getElementById('second');
      function select(button) {
        if (button.classList.contains('ant-btn-loading')) return;
        const promote = document.createElement('button');
        promote.textContent = 'Promote';
        promote.onclick = () => document.body.textContent = 'Promoted ' + button.id;
        document.body.append(promote);
      }
      first.onclick = () => select(first);
      second.onclick = () => select(second);
      setTimeout(() => first.classList.remove('ant-btn-loading'), 1000);
    </script>
  `);
  await selectKargoFreightAndPromote(page);
  await expect(page.getByText('Promoted first', { exact: true })).toBeVisible();
});
