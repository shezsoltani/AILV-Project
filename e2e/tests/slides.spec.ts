import { expect, test } from '@playwright/test';
import { register } from './account';

test('Folien generieren', async ({ page }) => {
  await register(page);

  await page.goto('/slides/generate');
  await page.getByLabel('KI-Anbieter').selectOption('ollama');
  await page.getByLabel('Thema').fill('Datenbankindizes');
  await page.getByLabel('Anzahl').fill('5');
  await page.locator('form').getByRole('button', { name: 'Folien generieren' }).click();

  const result = page.getByRole('dialog', { name: 'Generierte Folien' });
  await expect(result.getByText('Beispielfolie 1').first()).toBeVisible();
  await expect(result.getByText('Beispielfolie 5').first()).toBeAttached();
});
