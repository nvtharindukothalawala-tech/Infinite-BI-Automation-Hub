// Local startup entry point. Keep the normal client ready event authoritative.
// Compatibility workaround verified on the local WhatsApp session on 2026-12-09.
const path = require('path');
const { createRequire } = require('module');
const waRequire = createRequire(require.resolve('whatsapp-web.js'));
const puppeteerRequire = createRequire(waRequire.resolve('puppeteer'));
const coreDir = path.dirname(puppeteerRequire.resolve('puppeteer-core'));
const { CdpFrame } = require(path.join(coreDir, 'cdp', 'Frame.js'));

for (const method of ['addPreloadScript', 'addExposedFunctionBinding']) {
    const original = CdpFrame.prototype[method];
    if (typeof original !== 'function') throw new Error('Unsupported Puppeteer version; review compatibility workaround.');
    CdpFrame.prototype[method] = async function (...args) {
        const page = this.page();
        const mainFrame = page.mainFrame();
        const session = this.client;
        const mainSession = mainFrame.client;
        try {
            return await original.apply(this, args);
        } catch (error) {
            if (this !== mainFrame && session !== mainSession && session.detached === true &&
                mainSession.detached === false && !page.isClosed() && error.name === 'TargetCloseError') {
                console.log('[FIX] Detached child frame handled: ' + method);
                return;
            }
            throw error;
        }
    };
}
console.log('[FIX] Compatibility workaround active');
require('./index.js');
