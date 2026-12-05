import { expect, test } from '@playwright/test'

import {
  cleanupAudit,
  seedAudit,
  signInAsReviewer,
  type SeededAudit,
} from './support'

let audit: SeededAudit

test.beforeAll(() => {
  audit = seedAudit()
})

test.afterAll(() => {
  if (audit) cleanupAudit(audit)
})

test('shows only the assigned live complaint and its submitted narrative', async ({ page }) => {
  await signInAsReviewer(page, audit)
  await page.locator('.sidebar').getByRole('button', { name: 'Live complaints', exact: true }).click()
  const row = page.locator('tbody tr').filter({ hasText: audit.marker })
  await expect(row).toBeVisible()
  await row.getByRole('button', { name: /View complaint/ }).click()
  const drawer = page.getByRole('dialog')
  await expect(drawer).toBeVisible()
  await expect(drawer.getByText('Synthetic submitted narrative used only for the browser test.')).toBeVisible()
  await expect(drawer.getByText(/Assigned or authorized/)).toBeVisible()
  await expect(drawer.getByText('PRIVATE NARRATIVE BODY MUST NOT BE PERSISTED')).toHaveCount(0)
})
