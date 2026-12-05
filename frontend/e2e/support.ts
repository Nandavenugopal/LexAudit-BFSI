import { execFileSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { Page } from '@playwright/test'

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const seedScript = resolve(projectRoot, 'frontend', 'e2e', 'seed_audit.py')
const bundledPython = resolve(projectRoot, '.venv', 'Scripts', 'python.exe')

export type SeededAudit = {
  id: number
  complaintId: number
  marker: string
  reviewerEmail: string
  reviewerPassword: string
}

function pythonCommand() {
  if (process.env.LEXAUDIT_E2E_PYTHON) return process.env.LEXAUDIT_E2E_PYTHON
  return existsSync(bundledPython) ? bundledPython : 'python'
}

function runSeedCommand(...args: string[]) {
  return execFileSync(pythonCommand(), [seedScript, ...args], {
    cwd: projectRoot,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  }).trim()
}

export function seedAudit(): SeededAudit {
  return JSON.parse(runSeedCommand('seed')) as SeededAudit
}

export function cleanupAudit(audit: SeededAudit) {
  runSeedCommand('cleanup', String(audit.id), audit.marker)
}

export function cleanupSignup(email: string) {
  runSeedCommand('cleanup-signup', email)
}

export async function enterReviewQueue(page: Page) {
  await page.goto('/')
  await page.locator('.sidebar').getByRole('button', { name: /Review queue/ }).click()
}

export async function signInAsReviewer(page: Page, audit: SeededAudit, tryInvalidCredential = false) {
  await page.goto('/')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()

  if (tryInvalidCredential) {
    await page.getByLabel('Work email').fill('invalid@example.test')
    await page.getByLabel('Password').fill('incorrect-e2e-password')
    await page.locator('form.auth-form').getByRole('button', { name: 'Sign in' }).click()
    await page.getByText('Email or password is incorrect.').waitFor()
  }

  await page.getByLabel('Work email').fill(audit.reviewerEmail)
  await page.getByLabel('Password').fill(audit.reviewerPassword)
  await page.locator('form.auth-form').getByRole('button', { name: 'Sign in' }).click()
  await page.locator('.sidebar').getByText('reviewer', { exact: true }).waitFor()
  await page.locator('.sidebar').getByRole('button', { name: /Review queue/ }).click()
}

export async function recordDecision(
  page: Page,
  audit: SeededAudit,
  decision: 'approved' | 'rejected' | 'escalated' | 'needs_information',
  comments: string,
) {
  const row = page.locator(`[data-audit-row="${audit.id}"]`)
  await row.waitFor()
  await row.getByRole('button', { name: 'Review' }).click()
  const details = page.locator(`[data-review-details="${audit.id}"]`)
  await details.locator('select').selectOption(decision)
  await details.getByPlaceholder('Reviewer comments (optional)').fill(comments)
  await details.getByRole('button', { name: 'Record decision' }).click()
  await row.getByText(`Decision: ${decision}`).waitFor()
}
