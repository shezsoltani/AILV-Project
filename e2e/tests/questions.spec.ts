import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';
import { register } from './account';

const TOPIC = 'Datenbankindizes';

async function exportAs(page: Page, menuItem: string): Promise<Buffer> {
  await page.getByRole('button', { name: 'Exportieren' }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: menuItem }).click();
  return readFile(await (await download).path());
}

test('Fragen generieren, speichern und aus dem Archiv exportieren', async ({ page }) => {
  await register(page);

  await page.goto('/generate');
  await page.getByLabel('KI-Anbieter').selectOption('ollama');
  await page.getByLabel('Thema').fill(TOPIC);
  await page.getByText('Eigenen Text ergänzen').click();
  await page.getByLabel('Zusätzlicher Text').fill('Ein Index beschleunigt das Suchen in einer Tabelle.');
  await page.getByLabel('Anzahl').fill('3');
  await page.locator('form').getByRole('button', { name: 'Fragen generieren' }).click();

  const result = page.getByRole('dialog', { name: 'Generierte Fragen' });
  await expect(result.getByText('Belegt', { exact: true })).toHaveCount(3);
  await result.getByRole('button', { name: 'Fragen speichern' }).click();
  await expect(result.getByRole('alert')).toContainText('Fragen gespeichert');

  await page.goto('/archive');
  await page.getByRole('button', { name: `Thema ${TOPIC} öffnen` }).click();
  await expect(page.getByRole('heading', { name: TOPIC })).toBeVisible();

  const pdf = await exportAs(page, 'Als PDF exportieren');
  expect(pdf.subarray(0, 5).toString()).toBe('%PDF-');

  const moodle = (await exportAs(page, 'Als Moodle XML exportieren')).toString();
  expect(moodle.match(/<question type="multichoice">/g)).toHaveLength(3);
});
