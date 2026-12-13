import { test, expect, Page } from '@playwright/test'

async function signInAsAdmin(page: Page) {
  await page.goto('/login')
  const quickBtn = page.getByRole('button', { name: /Milan Super Admin/i })
  await expect(quickBtn).toBeVisible({ timeout: 20000 })
  await expect(async () => {
    if (!page.url().includes('/dashboard')) {
      await quickBtn.click()
    }
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 25000 })
  }).toPass({ timeout: 55000 })
  await expect(page.getByRole('heading', { name: /Dashboard Overview/i })).toBeVisible({ timeout: 30000 })
}

test.describe('AI Copilot & Knowledge Base RAG Flows', () => {
  test('should verify dashboard quick-start guide and stream an AI Copilot response', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)

    // Quick-start guide card renders on dashboard for first-time reviewers
    await expect(page.getByText('Query Live Data with AI Copilot')).toBeVisible({ timeout: 15000 })

    await page.getByRole('link', { name: /AI Copilot/i }).first().click()
    await expect(page).toHaveURL(/\/ai-assistant/, { timeout: 45000 })
    await expect(page.getByRole('heading', { name: /BusinessOS AI Copilot/i })).toBeVisible({ timeout: 45000 })
    await expect(page.getByText(/Live Database Connected/i)).toBeVisible()

    // Start a clean session before submitting prompt
    const newChatBtn = page.getByRole('button', { name: /New Conversation/i })
    if (await newChatBtn.isVisible()) {
      await newChatBtn.click()
    }

    const prompt = `E2E Headcount Check ${Date.now()}`
    const promptBox = page.getByPlaceholder(/Ask anything or enter 'SQL: SELECT/i)
    await expect(promptBox).toBeVisible()
    await promptBox.fill(prompt)
    await promptBox.press('Enter')

    // User prompt and streamed/persisted BusinessOS Copilot reply appear
    await expect(page.locator('main').getByText(prompt).first()).toBeVisible({ timeout: 15000 })
    await expect(page.locator('main').getByText('BusinessOS Copilot', { exact: true }).first()).toBeVisible({ timeout: 25000 })
  })

  test('should browse, search, and index a policy document in Knowledge Base', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)
    await page.getByRole('link', { name: /Knowledge Base/i }).first().click()

    await expect(page.getByRole('heading', { name: /Enterprise Knowledge Base/i })).toBeVisible({ timeout: 30000 })
    await expect(page.getByText(/Semantic Embeddings Active/i)).toBeVisible()

    // Ask AI RAG policy assistant
    const ragInput = page.getByPlaceholder(/What are our Net 30 payment terms/i)
    await ragInput.fill('Net 30 payment terms')
    await page.getByRole('button', { name: /Ask AI/i }).click()
    await expect(page.getByText(/Sources:/i)).toBeVisible({ timeout: 15000 })

    // Open Add Policy modal and index a new policy
    await page.getByRole('button', { name: /Add Policy/i }).click()
    const uniqueTitle = `E2E Travel Policy ${Date.now()}`
    await page.getByPlaceholder('e.g. Vendor SLA & Incident Response Policy').fill(uniqueTitle)
    await page.getByPlaceholder('Short one-line overview...').fill('Automated E2E policy test summary')
    await page.getByPlaceholder('Write SOP guidelines, SLA targets, or compliance procedures...').fill(
      'All international flights require manager sign-off.'
    )
    await page.getByRole('button', { name: 'Save & Index', exact: true }).click()

    await expect(page.getByText(uniqueTitle).first()).toBeVisible({ timeout: 20000 })
  })
})
