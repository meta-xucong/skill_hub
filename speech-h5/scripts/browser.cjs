/* Keep setup and the real browser audit on the same Playwright installation. */
const path = require('node:path')
const os = require('node:os')
const home = path.join(os.homedir(), '.codex')
const roots = [...new Set([process.env.CODEX_HOME || home, home])]
  .flatMap(h => ['browser', ''].map(d => path.resolve(h, 'skill-deps', 'speech-h5', d)))
const paths = [process.cwd(), __dirname, ...roots, ...(process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean)]
function resolveBrowser() {
  const entry = require.resolve('playwright', {paths})
  const pkg = require.resolve('playwright/package.json', {paths})
  return {playwright: require(entry), version: require(pkg).version, cli: path.join(path.dirname(pkg), 'cli.js')}
}
async function probe() {
  const info = {status: 'missing'}
  let browser
  try {
    const p = resolveBrowser()
    Object.assign(info, {version: p.version, cli: p.cli, status: 'launch-failed'})
    browser = await p.playwright.chromium.launch({timeout: 20000, args: ['--mute-audio', '--no-proxy-server']})
    const page = await browser.newPage()
    await page.setContent('<title>H5</title>')
    if (await page.title() === 'H5') info.status = 'ready'
    info.chromium = browser.version()
  } catch (e) {
    if (info.cli && /Executable doesn't exist|executable not found/i.test(e.message)) info.status = 'no-chromium'
    info.error = e.message.split('\n')[0].slice(0, 180)
  } finally {
    if (browser) await browser.close()
  }
  console.log(JSON.stringify(info))
}
module.exports = resolveBrowser
if (require.main === module) probe().catch(() => {process.exitCode=1})
