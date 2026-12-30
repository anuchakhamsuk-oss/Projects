import { expect, test, type Page } from '@playwright/test'

// One owner's first hour with the app, in order, against the real backend, job workers and video renderer.
test.describe.configure({ mode: 'serial' })
const PASSWORD = 'e2e-only-password'
const SCREENS: [string, string][] = [['/', 'Overview'], ['/revenue', 'Revenue analytics'], ['/finance', 'Profit & expenses'], ['/accounts', 'Accounts'], ['/growth', 'Social growth'], ['/content', 'Content factory'], ['/research', 'Product research'], ['/radar', 'Opportunity radar'], ['/crm', 'Sales & CRM'], ['/products', 'Digital products'], ['/automation', 'Automation'], ['/tasks', 'Live tasks'], ['/decisions', 'Decisions'], ['/experiments', 'Experiments'], ['/health', 'System health'], ['/settings', 'Security & settings']]

let page: Page
const problems: string[] = []
const button = (name: string | RegExp) => page.getByRole('button', { name, exact: typeof name === 'string' })
const dialog = () => page.getByRole('dialog').last()
const submit = (name: string) => dialog().getByRole('button', { name, exact: true }).click()

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage({ reducedMotion: 'reduce' })
  page.on('pageerror', (e) => problems.push(`${page.url()} ${e.message}`))
  page.on('response', (r) => { if (r.status() >= 500) problems.push(`${r.status()} ${r.url()}`) })
})
test.afterAll(() => page.close())
test.afterEach(() => { expect(problems.splice(0)).toEqual([]) })

test('sets a password and signs in', async () => {
  await page.goto('/')
  await page.getByLabel('Password', { exact: true }).fill('short')
  await button('Set password and start').click()
  await expect(page.getByRole('alert')).toHaveText('Use at least 10 characters')
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByLabel('Repeat password').fill(PASSWORD)
  await button('Set password and start').click()
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible()
  await expect(page.getByTestId('demo-banner')).toHaveCount(0)

  await button('Sign out').click()
  await page.getByLabel('Password', { exact: true }).fill('not-the-password')
  await button('Sign in').click()
  await expect(page.getByRole('alert')).toHaveText('Wrong password')
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await button('Sign in').click()
  await expect(page.getByRole('heading', { name: 'Overview', level: 1 })).toBeVisible()
})

test('records money and shows it on the overview', async () => {
  await page.goto('/finance')
  await button('Revenue').first().click()
  await submit('Save')
  await expect(dialog().getByText('Required').first()).toBeVisible()
  await dialog().getByLabel('Amount').fill('1,250.50')
  await dialog().getByLabel(/^Description/).fill('First sale')
  await submit('Save')
  await expect(page.getByRole('cell', { name: 'First sale' })).toBeVisible()
  await expect(page.getByRole('cell', { name: '+฿1,250.50' })).toBeVisible()
  await button('Expense').first().click()
  await dialog().getByLabel('Amount').fill('250.50')
  await submit('Save')
  await page.goto('/')
  await expect(page.getByText('฿1,251').first()).toBeVisible()
  await expect(page.getByText('฿1,000').first()).toBeVisible() // profit
})

test('imports accounts after a preview and skips bad rows', async () => {
  await page.goto('/accounts')
  await button('Import').click()
  const csv = 'platform,platform_account_id,name\nfacebook,100000000000777,E2E Page\nyoutube,not-a-channel,Broken\n'
  await dialog().getByLabel('CSV file').setInputFiles({ name: 'accounts.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
  await expect(dialog().getByText('1 new rows, 0 already recorded or updated, 1 with problems')).toBeVisible()
  await submit('Import 1 rows')
  await expect(page.getByRole('cell', { name: /E2E Page/ })).toBeVisible()
  await expect(page.getByText('Broken')).toHaveCount(0)
})

test('turns a lead into a proposal', async () => {
  await page.goto('/crm?tab=services')
  await button(/Add (a )?service/).first().click()
  await dialog().getByLabel('Name', { exact: false }).first().fill('One-page website')
  await dialog().getByLabel(/^Price/).fill('8900')
  await dialog().locator('button[type=submit]').click()
  await expect(page.getByText('One-page website').first()).toBeVisible()
  await page.goto('/crm')
  await button('Add lead').first().click()
  await dialog().getByLabel('Business or person').fill('E2E Bakery')
  await dialog().getByLabel(/^What they need/).fill('A website with a menu')
  await submit('Add lead')
  await expect(page.getByRole('heading', { name: 'E2E Bakery' })).toBeVisible()
  await button('Proposal').click()
  await dialog().getByLabel(/One-page website/).check()
  await submit('Create draft')
  await expect(dialog().getByText('฿8,900').first()).toBeVisible()
})

test('makes a video, asks for approval, and prepares it for the right account', async () => {
  test.setTimeout(180_000)
  await page.goto('/content')
  await button('New video').first().click()
  await dialog().getByLabel('Topic').fill('Cleaning a coffee grinder')
  await dialog().getByLabel('Format').selectOption('list')
  await dialog().getByLabel(/^Facts/).fill('Unplug it first\nBrush the burrs once a week\nRice can damage some burrs')
  await dialog().getByLabel('Length in seconds').fill('12')
  await dialog().getByLabel('Language').selectOption('en')
  await submit('Write the script')
  await expect(page.getByText('Quality check')).toBeVisible()
  await button('Render').click()
  await submit('Start rendering')
  await expect(button('Post')).toBeEnabled({ timeout: 150_000 })
  await expect(page.locator('video')).toBeVisible()

  // a newly imported account may not post until its owner allows it
  await button('Post').click()
  await expect(dialog()).toContainText('No account allows posting yet')
  await dialog().getByRole('link', { name: 'Go to accounts' }).click()
  await page.getByRole('cell', { name: /E2E Page/ }).click()
  await page.getByRole('switch', { name: 'Allow posts to be queued' }).click()
  await expect(page.getByRole('switch', { name: 'Allow posts to be queued' })).toBeChecked()
  await page.goto('/content')
  await page.getByRole('cell', { name: /coffee grinder/i }).first().click()
  await button('Post').click()
  await dialog().getByLabel(/E2E Page/).check()
  await submit('Add to queue')
  await page.goto('/automation')
  const card = page.getByRole('article').first()
  await card.getByText('Exact request').click()
  await expect(card).toContainText('E2E Page')
  await card.getByRole('button', { name: 'Approve' }).click()
  await page.goto('/content?tab=queue')
  await button('Open package').click({ timeout: 30_000 })
  await expect(dialog()).toContainText('Post to E2E Page on Facebook')
})

test('stops and restarts everything', async () => {
  await button('Close').click()
  await button('Emergency stop').click()
  await submit('Stop everything')
  await expect(page.getByText('Emergency stop is on')).toBeVisible()
  await button('Clear stop').click()
  await expect(page.getByText('Automation on')).toBeVisible()
})

test('connects an AI assistant and removes it', async () => {
  await page.goto('/settings')
  await page.getByRole('tab', { name: 'Connections' }).click()
  await button('Connect assistant').click()
  await dialog().getByLabel('Your password').fill(PASSWORD)
  await submit('Connect')
  await expect(page.getByText(/claude mcp add --scope user revenue-os/)).toBeVisible()
  await button('Remove').click()
  await expect(page.getByText('No assistant is connected.')).toBeVisible()
})

test('keeps example data apart from real data', async () => {
  await button('Demo').click()
  await expect(page.getByTestId('demo-banner')).toBeVisible()
  const seeded = await page.request.post('/api/demo/seed', { headers: { 'x-revenue-os': '1' } })
  expect(seeded.ok()).toBeTruthy()
  await page.goto('/crm')
  await expect(page.getByText('E2E Bakery')).toHaveCount(0)
  await expect(page.getByText(/^Demo /).first()).toBeVisible()
})

test('opens every screen in both languages and sizes without errors', async () => {
  const seen: string[] = []
  page.on('console', (m) => { if (m.type() === 'error') seen.push(`${page.url()} ${m.text()}`) })
  for (const width of [1360, 390]) {
    await page.setViewportSize({ width, height: 900 })
    for (const [path, title] of SCREENS) {
      await page.goto(path)
      await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
      await expect(page.locator('.skeleton')).toHaveCount(0)
      expect(await page.locator('main').evaluate((m) => m.scrollWidth - m.clientWidth), `${path} is wider than ${width}`).toBeLessThanOrEqual(0)
    }
  }
  await page.setViewportSize({ width: 1360, height: 900 })
  await page.evaluate(() => localStorage.setItem('ros.lang', 'th'))
  for (const [path] of SCREENS) {
    await page.goto(path)
    await expect(page.locator('.skeleton')).toHaveCount(0)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/[ก-๙]/)
  }
  expect(seen).toEqual([])
})

test('returns to real data untouched', async () => {
  await page.evaluate(() => localStorage.setItem('ros.lang', 'en'))
  await page.goto('/crm')
  await button('Real').click()
  await expect(page.getByTestId('demo-banner')).toHaveCount(0)
  await page.goto('/crm')
  await expect(page.getByText('E2E Bakery')).toBeVisible()
  await expect(page.getByText(/^Demo /)).toHaveCount(0)
})
