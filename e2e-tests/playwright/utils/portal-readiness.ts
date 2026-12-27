import { expect, type APIRequestContext, type Page } from '@playwright/test';

export async function waitForArgoApplication(request: APIRequestContext, origin: string, namespace: string, name: string) {
  // Argo CD can return 403 for an Application that has not been created yet.
  // Use the browser's authenticated request context, not a separate admin login.
  await expect.poll(async () => {
    const response = await request.get(`${origin}/api/v1/applications/${encodeURIComponent(name)}`, {
      params: { appNamespace: namespace },
      timeout: 5_000,
      maxRedirects: 0,
    });
    const status = response.status();
    await response.dispose();
    if (![200, 403, 404].includes(status)) {
      throw new Error(`Unexpected HTTP ${status} while waiting for Argo CD Application ${namespace}/${name}`);
    }
    return status;
  }, {
    timeout: 60_000,
    intervals: [1_000, 2_000, 5_000],
    message: `Waiting for Argo CD Application ${namespace}/${name} to become accessible`,
  }).toBe(200);
}

export async function selectKargoFreightAndPromote(page: Page) {
  // Ant Design's loading button can still pass Playwright's enabled check.
  // Keep the first Freight selection, but only click it when loading has finished.
  const select = page.getByRole('button', { name: 'Select', exact: true }).first()
    .and(page.locator('button:not(.ant-btn-loading)'));
  await select.click({ timeout: 30_000 });
  await page.getByRole('button', { name: 'Promote', exact: true }).click({ timeout: 10_000 });
}
