import { randomUUID } from 'node:crypto'

import { expect, test } from '@playwright/test'

import { cleanupSignup } from './support'

const email = `playwright-e2e-signup-${randomUUID()}@example.test`
const password = `E2E-${randomUUID()}-LongPassword!`

test.afterAll(() => {
  cleanupSignup(email)
})

test('public registration creates a standard analyst account and protects privileged APIs', async ({ page }) => {
  test.setTimeout(180_000)
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.getByLabel('Name').fill('E2E Analyst')
  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.locator('main').getByRole('button', { name: 'Create analyst account' }).click()
  await expect(page.getByText('Account created. Sign in to open your workspace.')).toBeVisible()

  await page.getByLabel('Work email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.locator('form.auth-form').getByRole('button', { name: 'Sign in' }).click()
  await expect(page.locator('.sidebar').getByText('analyst', { exact: true })).toBeVisible()
  await expect(page.locator('.sidebar').getByRole('button', { name: /Review queue/ })).toHaveCount(0)
  await expect(page.locator('.sidebar').getByRole('button', { name: /Administration/ })).toHaveCount(0)

  const adminStatus = await page.evaluate(async () => {
    const response = await fetch('/api/admin/users', { credentials: 'include' })
    return response.status
  })
  expect(adminStatus).toBe(403)

  const marker = email.replace('@example.test', '')
  const complaintTitle = `${marker} live complaint`
  await page.locator('.sidebar').getByRole('button', { name: 'Live complaints', exact: true }).click()
  const intake = page.locator('.intake-panel')
  await intake.getByLabel('Complaint title').fill(complaintTitle)
  await intake.getByLabel('Complaint details').fill('Synthetic E2E complaint details; no real consumer information.')
  await intake.getByLabel('Narrative, if available').fill('A synthetic payment was not posted after a test transaction.')
  await intake.getByLabel('Product').fill('Checking account')
  await intake.getByLabel('Issue').fill('Payment posting')
  await intake.getByLabel('Company').fill('Synthetic E2E Bank')
  await intake.getByLabel('State').fill('CA')

  const submissionResponse = page.waitForResponse((response) =>
    response.url().endsWith('/api/complaints/') && response.request().method() === 'POST',
  )
  await intake.getByRole('button', { name: 'Submit and analyze complaint' }).click()
  const submitted = await submissionResponse
  expect(submitted.status()).toBe(201)
  const complaint = await submitted.json() as { id: number }

  await expect(page.getByText(/Integrated analysis #\d+ was saved for human review\./))
    .toBeVisible({ timeout: 150_000 })
  const history = await page.evaluate(async (complaintId) => {
    const response = await fetch(`/api/complaints/${complaintId}/analyses`, { credentials: 'include' })
    return { status: response.status, analyses: await response.json() }
  }, complaint.id)
  expect(history.status).toBe(200)
  expect(history.analyses).toHaveLength(1)
  expect(history.analyses[0].report.complaint_summary.title).toBe(complaintTitle)
  expect(history.analyses[0].report.module_statuses.ml.status).toBe('completed')
  expect(history.analyses[0].report.human_review_required).toBe(true)
})
