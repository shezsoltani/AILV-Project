import { expect, test } from '@playwright/test';
import { PASSWORD, register } from './account';

test('Registrieren, abmelden und wieder anmelden', async ({ page }) => {
  const username = await register(page);

  await page.getByRole('button', { name: 'Abmelden' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Abmelden' }).click();
  await expect(page.getByRole('heading', { name: 'Anmelden' })).toBeVisible();

  await page.getByLabel('Benutzername').fill(username);
  await page.getByLabel('Passwort', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Anmelden' }).click();
  await expect(page.getByRole('button', { name: `Angemeldet als ${username}` })).toBeVisible();
});

test('Geschützte Seite führt ohne Anmeldung zum Login', async ({ page }) => {
  await page.goto('/archive');

  await expect(page).toHaveURL('/login');
  await expect(page.getByText('Bitte melden Sie sich an, um das Fragenarchiv zu öffnen.')).toBeVisible();
});
