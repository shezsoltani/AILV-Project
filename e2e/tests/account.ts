import { randomUUID } from 'node:crypto';
import { expect, type Page } from '@playwright/test';

export const PASSWORD = 'E2e-Testkonto-2026!';

// Jeder Test bekommt ein eigenes Konto und ist damit von den anderen unabhängig.
export async function register(page: Page): Promise<string> {
  const username = `e2e-${randomUUID().slice(0, 8)}`;
  await page.goto('/register');
  await page.getByLabel('Benutzername').fill(username);
  await page.getByLabel('E-Mail-Adresse').fill(`${username}@example.com`);
  await page.getByLabel('Passwort', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Passwort bestätigen', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Konto erstellen' }).click();
  await expect(page.getByRole('button', { name: 'Abmelden' })).toBeVisible();
  return username;
}
