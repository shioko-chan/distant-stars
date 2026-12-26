/** Capture the web branch without checking it out or changing its scene/material code. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';
import { createServer } from 'vite';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const reference = process.argv[2] ?? 'web';
const label = process.argv[3] ?? 'web';
if (!/^[a-zA-Z0-9_-]+$/.test(label)) throw new Error('Invalid output label');
const directory = path.join(root, 'unreal/Saved/Review', label);
if (fs.existsSync(directory)) throw new Error(`Preserving existing capture: ${directory}. Supply a new label.`);
const harness = path.join(root, 'unreal/Saved/Review/WebHarness');
function command(name, args, options = {}) {
    const result = spawnSync(name, args, { cwd: root, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, ...options });
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error(`${name}: ${result.stderr ?? result.status}`);
    return result.stdout;
}
const commit = command('git', ['rev-parse', '--verify', `${reference}^{commit}`]).trim();
const originalPackage = JSON.parse(command('git', ['show', `${commit}:package.json`]));
fs.mkdirSync(harness, { recursive: true });
// Only this generated source directory is replaced. It contains no working-tree edits.
fs.rmSync(path.join(harness, 'src'), { recursive: true, force: true });
const archive = command('git', ['archive', '--format=tar', commit, 'src'], { encoding: null });
command('tar', ['-xf', '-', '-C', harness], { input: archive });
if (!fs.existsSync(path.join(harness, 'public'))) fs.symlinkSync(path.join(root, 'public'), path.join(harness, 'public'));
for (const resource of ['catGait.json', 'earth']) {
    const destination = path.join(harness, 'src/content', resource);
    const source = path.join(root, 'src/content', resource);
    if (!fs.existsSync(destination) && fs.existsSync(source)) fs.symlinkSync(source, destination);
}
fs.writeFileSync(path.join(harness, 'package.json'), JSON.stringify({
    private: true, type: 'module', dependencies: { three: originalPackage.dependencies.three, playwright: '1.62.1' },
}, null, 2));
fs.mkdirSync(path.join(harness, 'node_modules'), { recursive: true });
for (const [name, source] of [['three', process.env.REVIEW_THREE_PATH], ['playwright', process.env.PLAYWRIGHT_MODULE]]) {
    const destination = path.join(harness, 'node_modules', name);
    if (source && !fs.existsSync(destination)) fs.symlinkSync(path.resolve(source), destination);
}
if (!fs.existsSync(path.join(harness, 'node_modules/three/package.json')) || !fs.existsSync(path.join(harness, 'node_modules/playwright/package.json'))) {
    command('npm', ['install', '--ignore-scripts', '--no-audit', '--no-fund'], { cwd: harness, stdio: 'inherit' });
}
if (JSON.parse(fs.readFileSync(path.join(harness, 'node_modules/three/package.json'))).version !== originalPackage.dependencies.three) {
    throw new Error('Three.js version does not match the web branch');
}
const scenePath = path.join(harness, 'src/presentation/bridgeScene.ts');
let source = fs.readFileSync(scenePath, 'utf8');
function replaceOnce(from, to) {
    if (source.split(from).length !== 2) throw new Error(`Web capture hook no longer matches exactly once: ${from}`);
    source = source.replace(from, to);
}
replaceOnce('    let active = true;', '    let reviewPose: any;\n    let active = true;');
replaceOnce('    const manager = new THREE.LoadingManager();', `    const manager = new THREE.LoadingManager();
    manager.onError = url => { (window as any).reviewResourceErrors ??= []; (window as any).reviewResourceErrors.push(url); };`);
replaceOnce('const wallDelta = lastTime ?', 'const wallDelta = !reviewPose && lastTime ?');
replaceOnce('            camera.position.add(walkOffset);', `            camera.position.add(walkOffset);
            if (reviewPose) {
                camera.position.fromArray(reviewPose.position);
                camera.lookAt(new THREE.Vector3().fromArray(reviewPose.target));
                camera.fov = reviewPose.fov;
            }`);
replaceOnce('            city.update(orbitSeconds, camera);', `            if (reviewPose) orbitSeconds = reviewPose.seconds;
            city.update(orbitSeconds, camera);`);
replaceOnce('        setActive(next: boolean) {', `        review(pose: any) { reviewPose = pose; renderer.setPixelRatio(1); resize(); },
        reviewInfo() {
            const gl = renderer.getContext(), debug = gl.getExtension('WEBGL_debug_renderer_info');
            return { renderer: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
                width: renderer.domElement.width, height: renderer.domElement.height,
                pixelRatio: renderer.getPixelRatio(), toneMappingExposure: renderer.toneMappingExposure };
        },
        setActive(next: boolean) {`);
fs.writeFileSync(scenePath, source);
const config = JSON.parse(fs.readFileSync(path.resolve(root, process.argv[4] ?? 'scripts/unreal/review-cameras.json')));
fs.writeFileSync(path.join(harness, 'index.html'), `<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,">
<style>html,body,#scene{margin:0;width:100%;height:100%;overflow:hidden}</style></head><body><div id="scene"></div>
<script type="module">
import {createBridgeScene} from './src/presentation/bridgeScene.ts';
window.reviewReady=false; window.reviewError=null;
const scene=createBridgeScene(document.getElementById('scene'), {
 onReady(){window.reviewReady=true}, onError(message){window.reviewError=message}, onProgress(){}, onPhase(){}, onComplete(){}
});
window.reviewScene=scene;
scene.review(${JSON.stringify({ ...config.cameras[0], seconds: config.seconds })});
</script></body></html>`);
const { chromium } = await import(pathToFileURL(path.join(harness, 'node_modules/playwright/index.mjs')));
const executablePath = process.env.CHROMIUM_PATH ?? command('which', ['chromium']).trim();
const server = await createServer({ root: harness, configFile: false, publicDir: path.join(root, 'public'),
    server: { host: '127.0.0.1', port: 5198, strictPort: true, fs: { allow: [root, harness, fs.realpathSync(path.join(harness, 'node_modules/three'))] } },
});
let browser;
try {
    await server.listen();
    browser = await chromium.launch({ executablePath, headless: true, args: [
        '--no-sandbox', '--enable-gpu', '--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=gl', '--disable-software-rasterizer',
    ] });
    const page = await browser.newPage({ viewport: { width: config.width, height: config.height }, deviceScaleFactor: 1 });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(`${message.location().url}: ${message.text()}`); });
    page.on('requestfailed', request => errors.push(`${request.url()}: ${request.failure()?.errorText}`));
    page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
    await page.goto('http://127.0.0.1:5198', { timeout: 120000 });
    await page.waitForFunction(() => window.reviewReady || window.reviewError, null, { timeout: 180000 });
    const failure = await page.evaluate(() => window.reviewError);
    if (failure) throw new Error([failure, ...errors, ...await page.evaluate(() => window.reviewResourceErrors ?? [])].join('\n'));
    const info = await page.evaluate(() => window.reviewScene.reviewInfo());
    if (/swiftshader|llvmpipe|software/i.test(info.renderer)) throw new Error(`Software renderer is not a valid hardware baseline: ${info.renderer}`);
    if (info.width !== config.width || info.height !== config.height) throw new Error('Web canvas resolution mismatch');
    fs.mkdirSync(directory, { recursive: true });
    for (const camera of config.cameras) {
        await page.evaluate(pose => window.reviewScene.review(pose), { ...camera, seconds: config.seconds });
        await page.evaluate(() => new Promise(resolve => {
            let frames = 0; function warm() { if (++frames >= 120) resolve(); else requestAnimationFrame(warm); } requestAnimationFrame(warm);
        }));
        await page.screenshot({ path: path.join(directory, `${camera.name}.png`) });
        console.log(`WEB_REVIEW: ${camera.name}`);
    }
    fs.writeFileSync(path.join(directory, 'run.json'), JSON.stringify({ commit, reference, captured: new Date().toISOString(),
        chromium: browser.version(), three: originalPackage.dependencies.three, config, info, errors,
        hooks: 'Camera position/target/vertical FOV; freeze wallDelta and orbitSeconds; pixel ratio 1. Original materials and lighting preserved.',
    }, null, 2));
    if (errors.length) throw new Error(`Web errors recorded: ${errors.join('\n')}`);
} finally {
    await browser?.close();
    await server.close();
}
