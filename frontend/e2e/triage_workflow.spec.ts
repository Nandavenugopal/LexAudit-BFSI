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

test('runs the unified live complaint workflow and renders explicit module and SHAP states', async ({ page }) => {
  await signInAsReviewer(page, audit)
  await page.locator('.sidebar').getByRole('button', { name: 'Regulatory analysis' }).click()

  const complaintSelect = page.getByLabel('Live complaint')
  await complaintSelect.selectOption(String(audit.complaintId))

  const prediction = {
    analysis_id: null,
    model_name: 'LexAudit-BFSI M5 LightGBM V2',
    model_version: 'M5_V2',
    target: 'Estimated likelihood of an untimely company response for this submission',
    score_label: 'Uncalibrated model score',
    untimely_response_score: 0.41,
    predicted_outcome: 'Potentially untimely response',
    threshold: 0.102,
    operating_mode: 'balanced_f1',
    calibration_applied: false,
    explanation_method: 'TreeSHAP (raw LightGBM output)',
    explanation_status: 'available',
    explanation_message: 'Synthetic test contributions only; no production prediction is represented.',
    top_factors: [{
      feature: 'issue',
      value: 'Test issue',
      shap_value: 0.32,
      direction: 'increases_risk',
    }],
    model_limitations: ['Test fixture only; model limitations are displayed in production responses.'],
    interpretation: 'Historical response-timeliness decision support only.',
  }
  const report = {
    summary: 'Synthetic UI fixture; no regulatory evidence is represented.',
    analysis_status: 'abstained',
    relevant_regulations: [],
    observations: ['This is a browser-test fixture.'],
    missing_information: [],
    limitations: ['No regulatory evidence is included in this test fixture.'],
    human_review_required: true,
    human_review_questions: ['Review the test fixture.'],
    abstention_reason: 'No regulatory evidence was supplied to the browser fixture.',
    workflow_status: 'partial',
    complaint_summary: {
      complaint_id: audit.complaintId,
      date_received: null,
      title: 'Synthetic E2E complaint',
      details: 'Synthetic complaint details.',
      product: 'Test product',
      sub_product: null,
      issue: 'Test issue',
      sub_issue: null,
      company: 'Test company',
      state: 'CA',
      submitted_via: 'Web',
    },
    prediction,
    narrative_findings: {
      narrative_availability: 'available',
      message: 'Synthetic narrative-classification fixture; no narrative text is included.',
      source_product: null,
      source_issue: null,
      predicted_product: 'Test product',
      predicted_issue: 'Test issue',
      important_keywords: ['test', 'fixture'],
      model_name: 'TF-IDF + Logistic Regression',
      model_version: 'test-only',
      model_limitations: ['Synthetic fixture only.'],
    },
    module_statuses: {
      ml: { status: 'completed', message: 'Synthetic explanation fixture.' },
      narrative: { status: 'available', message: 'Synthetic narrative fixture.' },
      regulatory: { status: 'abstained', message: 'No regulatory evidence supplied.' },
      citations: { status: 'not_applicable', message: 'No citations supplied.' },
    },
    citation_validation_status: 'not_applicable',
    human_review_recommendation: 'Test fixture only; no legal conclusion is represented.',
  }
  const result = {
    id: 91001,
    complaint_id: audit.complaintId,
    status: 'abstained',
    workflow_status: 'partial',
    provider: 'synthetic-test-fixture',
    created_at: '2026-01-01T00:00:00Z',
    report,
  }

  await page.route('**/api/complaints/*/analysis/jobs', async (route) => {
    await route.fulfill({
      status: 202,
      contentType: 'application/json',
      body: JSON.stringify({
        job_id: 'test-live-analysis-job',
        complaint_id: audit.complaintId,
        status: 'queued',
        stage: 'Queued for test fixture.',
        error: null,
        result: null,
      }),
    })
  })
  await page.route('**/api/complaints/analysis/jobs/test-live-analysis-job', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        job_id: 'test-live-analysis-job',
        complaint_id: audit.complaintId,
        status: 'completed',
        stage: 'Completed test fixture.',
        error: null,
        result,
      }),
    })
  })

  await page.getByRole('button', { name: 'Run unified complaint-to-evidence analysis' }).click()

  await expect(page.getByText('Integrated analysis #91001', { exact: true })).toBeVisible()
  await expect(page.getByText('Citations not_applicable')).toBeVisible()
  await expect(page.getByText('SHAP explanation: available')).toBeVisible()
  await expect(page.getByText('Synthetic UI fixture; no regulatory evidence is represented.')).toBeVisible()
  await expect(page.getByText('Narrative NLP findings')).toBeVisible()
  await expect(page.getByText(/pushes toward the untimely-response class/)).toBeVisible()
  await expect(page.getByText('PRIVATE NARRATIVE BODY MUST NOT BE PERSISTED')).toHaveCount(0)
})
