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

test.describe('Team Chat, Workflows & Settings End-to-End', () => {
  test('should connect Team Chat WebSocket and send a real-time message', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)
    await page.getByRole('link', { name: /Team Chat/i }).first().click()

    // Wait for channel list to hydrate and WebSocket badge inside ChatWindow header to connect
    await expect(page.getByText(/participants/i).first()).toBeVisible({ timeout: 45000 })
    await expect(page.locator('main').getByText('Live', { exact: true })).toBeVisible({ timeout: 15000 })

    const msgInput = page.getByPlaceholder('Type a message...')
    const testMsg = `E2E Live WS Message ${Date.now()}`
    await msgInput.fill(testMsg)
    await msgInput.press('Enter')

    await expect(page.getByText(testMsg).first()).toBeVisible({ timeout: 15000 })
  })

  test('should render and execute Workflows builder cleanly', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)

    await page.getByRole('link', { name: 'Workflows', exact: true }).first().click()
    await expect(page.getByText(/Active Automation Pipelines/i)).toBeVisible({ timeout: 30000 })
    await expect(page.getByText(/High-Value Order Auto-Dispatch/i).first()).toBeVisible()

    await page.getByRole('button', { name: /Simulate Run/i }).click()
    await expect(page.getByText(/Execution finished with exit status 0/i).first()).toBeVisible({ timeout: 20000 })
  })

  test('should render System Settings tabs and Ctrl+K live search cleanly', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)

    await page.getByRole('link', { name: 'Settings', exact: true }).first().click()
    await expect(page.getByRole('heading', { name: /System Settings/i })).toBeVisible({ timeout: 30000 })
    await page.getByRole('button', { name: /Security/i }).first().click()
    await expect(page.getByRole('button', { name: /General/i }).first()).toBeVisible()

    // Open global Command Palette and verify live DB search
    await page.getByRole('button', { name: /Search anything across workspace/i }).click()
    const paletteInput = page.getByPlaceholder(/Search clients, projects, tasks/i)
    await expect(paletteInput).toBeVisible({ timeout: 10000 })
    await paletteInput.fill('Alfreds')
    await expect(page.getByText(/Alfreds Futterkiste/i).first()).toBeVisible({ timeout: 15000 })
    await paletteInput.press('Escape')
  })

  test('should upload a PDF document and preview it inline via authenticated blob', async ({ page }) => {
    test.setTimeout(90000)
    await signInAsAdmin(page)

    await page.getByRole('link', { name: 'Documents', exact: true }).first().click()
    await expect(page.getByRole('heading', { name: /Document Management/i })).toBeVisible({ timeout: 30000 })

    const pdfName = `e2e_preview_${Date.now()}.pdf`
    const minimalPdf = Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n', 'utf-8')

    await page.getByRole('button', { name: /Upload Document/i }).click()
    await page.locator('input[type="file"]').setInputFiles({
      name: pdfName,
      mimeType: 'application/pdf',
      buffer: minimalPdf,
    })

    await expect(page.getByRole('heading', { name: pdfName })).toBeVisible({ timeout: 20000 })

    // Open preview from the uploaded document heading and verify authenticated /file blob iframe
    const fileRespPromise = page.waitForResponse(
      (resp) => resp.url().includes('/documents/') && resp.url().endsWith('/file')
    )
    await page.getByRole('heading', { name: pdfName }).click()
    const fileResp = await fileRespPromise
    expect(fileResp.status()).toBe(200)

    const previewFrame = page.locator(`iframe[title="${pdfName}"]`)
    await expect(previewFrame).toBeVisible({ timeout: 15000 })
    const frameSrc = await previewFrame.getAttribute('src')
    expect(frameSrc).toMatch(/^blob:/)

    // Close preview modal and clean up the uploaded E2E PDF
    await page.getByRole('button', { name: 'Close preview' }).click()
    await expect(previewFrame).toBeHidden()
    await page.getByRole('button', { name: 'Delete document' }).first().click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('heading', { name: pdfName })).toBeHidden({ timeout: 15000 })
  })
})
