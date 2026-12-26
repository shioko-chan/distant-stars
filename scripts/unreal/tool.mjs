import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const engine = path.resolve(process.env.UNREAL_ENGINE ?? '/media/Unreal/UE_5.8');
const project = path.join(root, 'unreal/DistantStars.uproject');
const operation = process.argv[2];

if (process.platform !== 'linux') {
    throw new Error('This launcher is for Linux. Open unreal/DistantStars.uproject in Unreal 5.8 on other platforms.');
}
if (operation !== 'play' && !fs.existsSync(path.join(engine, 'Engine/Build/Build.version'))) {
    throw new Error('Set UNREAL_ENGINE to your Unreal Engine 5.8 installation.');
}

const env = { ...process.env };
const nix = fs.existsSync('/etc/NIXOS');
if (nix) {
    const libraries = fs.readdirSync('/nix/store')
        .filter(name => /-nss-\d|-nspr-\d/.test(name))
        .map(name => path.join('/nix/store', name, 'lib'))
        .filter(dir => fs.existsSync(path.join(dir, 'libnss3.so')) || fs.existsSync(path.join(dir, 'libnspr4.so')));
    env.LD_LIBRARY_PATH = [...libraries, env.LD_LIBRARY_PATH].filter(Boolean).join(':');
}

function run(command, args = [], options = {}) {
    const result = spawnSync(nix ? 'steam-run' : command, nix ? [command, ...args] : args, {
        cwd: root, env, stdio: 'inherit', ...options
    });
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error(`${command} exited with ${result.status ?? result.signal}`);
}

const editor = path.join(engine, 'Engine/Binaries/Linux/UnrealEditor');
const presets = JSON.parse(fs.readFileSync(path.join(root, 'scripts/unreal/quality-presets.json')));
const qualityName = process.env.DS_QUALITY;
if (qualityName && !presets[qualityName]) throw new Error(`DS_QUALITY must be one of: ${Object.keys(presets).join(', ')}`);
const quality = presets[qualityName];
const qualityCommands = quality ? ['ViewDistance','AntiAliasing','Shadow','GlobalIllumination','Reflection','PostProcess','Texture','Effects','Foliage','Shading'].map(group => `sg.${group}Quality ${quality.level}`).join(',') + `,r.ScreenPercentage ${quality.screenPercentage},r.AntiAliasingMethod 4` : '';
const windowArgs = ['-windowed', '-ResX=1440', '-ResY=900', '-nosplash', '-nop4', ...(quality ? [`-ExecCmds=${qualityCommands}`] : []), ...process.argv.slice(3)];
function importResidence() {
    const newResidence = !fs.existsSync(path.join(root, 'unreal/Content/Maps/Residence.umap'));
    if (newResidence) {
        run(process.execPath, [path.join(root, 'scripts/unreal/export-surfaces.mjs')]);
        run(process.execPath, [path.join(root, 'node_modules/vite-node/vite-node.mjs'), 'scripts/unreal/residence-authoring.ts']);
    }
    run(editor + '-Cmd', [project, '-run=ImportResidence', '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
    if (newResidence) {
        preparePhotometry();
        for (const script of ['prepare-ground-detail.py', 'prepare-residence-materials.py',
            'prepare-furniture.py', 'prepare-facade-detail.py', 'prepare-orbital-visuals.py', 'prepare-strategic-materials.py', 'prepare-cinematic.py',
            'prepare-cinematic-structures.py', 'prepare-cinematic-skyline.py', 'warmup-cinematic-assets.py', 'prepare-daylight.py']) {
            run(editor + '-Cmd', [project, '-run=pythonscript',
                `-script=${path.join(root, 'scripts/unreal', script)}`,
                '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        }
        run(editor + '-Cmd', [project, '-run=ApplyResidenceLighting', '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
    }
}
function preparePhotometry() {
    run(editor + '-Cmd', [project, '-run=pythonscript',
        `-script=${path.join(root, 'scripts/unreal/prepare-photometry.py')}`,
        '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
}
function prepareReview() {
    run(editor + '-Cmd', [project, '-run=pythonscript',
        `-script=${path.join(root, 'scripts/unreal/prepare-review.py')}`,
        '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
}
function prepareUrbanismPlan() {
    run(process.execPath, [path.join(root, 'scripts/unreal/export-urbanism-source.cjs')]);
    run('python', [path.join(root, 'scripts/unreal/cinematic_urbanism_layout.py')]);
    run('python', [path.join(root, 'scripts/unreal/prepare-cinematic-urbanism.py'), '--validate-geometry']);
}
switch (operation) {
    case 'daylight-probe': {
        const label = process.argv[3];
        if (!label || !/^[a-zA-Z0-9_-]+$/.test(label)) throw new Error('Specify a new daylight probe label.');
        const cameraFile = path.resolve(root, process.argv[4] ?? 'scripts/unreal/review-cinematic-cameras.json');
        const directory = path.join(root, 'unreal/Saved/Review', `${label}-recovery`);
        const allModes = ['fog-auto', 'clear-auto', 'fog-fixed', 'clear-fixed'];
        const requestedMode = process.argv[5];
        if (requestedMode && ![...allModes, 'angle-28', 'angle-38', 'angle-52'].includes(requestedMode))
            throw new Error('Unknown probe mode: ' + requestedMode);
        const modes = requestedMode ? [requestedMode] : allModes;
        for (const suffix of ['recovery', ...modes]) {
            if (fs.existsSync(path.join(root, 'unreal/Saved/Review', `${label}-${suffix}`)))
                throw new Error(`Probe label already exists: ${label}-${suffix}`);
        }
        fs.mkdirSync(directory);
        const packages = ['Maps/Residence.umap', 'Residence/Materials/MI_HabitatAtmosphere.uasset'];
        const hashes = {};
        const hash = file => createHash('sha256').update(fs.readFileSync(file)).digest('hex');
        for (const name of packages) {
            const source = path.join(root, 'unreal/Content', name);
            fs.copyFileSync(source, path.join(directory, path.basename(name)));
            hashes[name] = hash(source);
        }
        fs.writeFileSync(path.join(directory, 'original-hashes.json'), JSON.stringify(hashes, null, 2));
        for (const mode of modes) {
            try {
                env.DS_DAYLIGHT_PROBE_MODE = mode;
                env.DS_DAYLIGHT_PROBE_OUTPUT = path.join(directory, `${mode}.json`);
                run(editor + '-Cmd', [project, '-run=pythonscript',
                    `-script=${path.join(root, 'scripts/unreal/probe-daylight.py')}`,
                    '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
                run(process.execPath, [path.join(root, 'scripts/unreal/tool.mjs'), 'review', `${label}-${mode}`, cameraFile]);
            } finally {
                for (const name of packages) {
                    const destination = path.join(root, 'unreal/Content', name);
                    fs.copyFileSync(path.join(directory, path.basename(name)), destination);
                    if (hash(destination) !== hashes[name]) throw new Error(`Probe recovery failed: ${name}`);
                }
                fs.writeFileSync(path.join(directory, `${mode}-restored.json`), JSON.stringify(hashes, null, 2));
            }
        }
        break;
    }
    case 'urbanism-plan':
        prepareUrbanismPlan();
        break;
    case 'urbanism-audit':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/verify-cinematic-urbanism.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'city-fabric':
        if (!fs.existsSync(path.join(root, 'unreal/Saved/Urbanism/fabric-source.json')))
            run(process.execPath, [path.join(root, 'scripts/unreal/export-urbanism-source.cjs'), '--fabric']);
        run('python', [path.join(root, 'scripts/unreal/city_fabric_layout.py')]);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-city-fabric.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'minerva':
        run('python', [path.join(root, 'scripts/assets/stage-minerva.py')]);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-minerva.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'urbanism': {
        const part = process.env.DS_URBANISM_PART;
        if (part && !['urbanism', 'landscape'].includes(part)) throw new Error('DS_URBANISM_PART must be urbanism or landscape');
        if (process.env.DS_URBANISM_REPLAN === '1' ||
            !fs.existsSync(path.join(root, 'unreal/Content/SceneData/cinematic-urbanism-plan.json')) ||
            !fs.existsSync(path.join(root, 'unreal/Saved/Urbanism/source.json')) ||
            !fs.existsSync(path.join(root, 'unreal/Saved/Urbanism/urban-road-mask.png'))) {
            prepareUrbanismPlan();
        }
        if (part !== 'landscape' && !fs.existsSync(path.join(root, 'unreal/Saved/Urbanism/fabric-plan.json'))) {
            run(process.execPath, [path.join(root, 'scripts/unreal/export-urbanism-source.cjs'), '--fabric']);
            run('python', [path.join(root, 'scripts/unreal/city_fabric_layout.py')]);
        }
        const scripts = part ? [`prepare-cinematic-${part}.py`] : ['prepare-cinematic-urbanism.py', 'prepare-cinematic-landscape.py'];
        if (part !== 'landscape') scripts.push('prepare-city-fabric.py', 'prepare-fabric-materials.py', 'prepare-far-transit.py');
        if (part !== 'landscape' && fs.existsSync(path.join(root, 'unreal/Saved/Review/minerva-stage.json')))
            scripts.push('prepare-minerva.py');
        for (const script of scripts) {
            run(editor + '-Cmd', [project, '-run=pythonscript',
                `-script=${path.join(root, 'scripts/unreal', script)}`,
                '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        }
        env.DS_CINEMATIC_WARMUP_PARTS = part === 'landscape' ? 'landscape' : part ? 'urbanism,fabric' : 'urbanism,landscape,fabric';
        if (scripts.includes('prepare-minerva.py')) env.DS_CINEMATIC_WARMUP_PARTS += ',minerva';
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/warmup-cinematic-assets.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    }
    case 'architecture-audit':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/verify-cinematic-architecture.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'architecture-warmup':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/warmup-cinematic-assets.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'architecture': {
        const part = process.env.DS_ARCHITECTURE_PART;
        if (part && !['structures', 'skyline'].includes(part)) throw new Error('DS_ARCHITECTURE_PART must be structures or skyline');
        for (const script of (part ? [`prepare-cinematic-${part}.py`] : ['prepare-cinematic-structures.py', 'prepare-cinematic-skyline.py'])) {
            run(editor + '-Cmd', [project, '-run=pythonscript',
                `-script=${path.join(root, 'scripts/unreal', script)}`,
                '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        }
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/warmup-cinematic-assets.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    }
    case 'cinematic':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-cinematic.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'facades':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-facade-detail.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'strategic':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-strategic-materials.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'sky':
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-orbital-visuals.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'materials':
        run(process.execPath, [path.join(root, 'scripts/unreal/export-surfaces.mjs')]);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-residence-materials.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-furniture.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'surfaces':
        run(process.execPath, [path.join(root, 'scripts/unreal/export-surfaces.mjs')]);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-surfaces.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        run(editor + '-Cmd', [project, '-run=ApplyResidenceSurfaces', '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-ground-detail.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'lighting':
        preparePhotometry();
        run(editor + '-Cmd', [project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal/prepare-daylight.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        run(editor + '-Cmd', [project, '-run=ApplyResidenceLighting', '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound']);
        break;
    case 'review-cameras':
        prepareReview();
        break;
    case 'review': {
        const label = process.argv[3] ?? new Date().toISOString().replace(/[:.]/g, '-');
        if (!/^[a-zA-Z0-9_-]+$/.test(label)) throw new Error('Review label must contain only letters, digits, underscores or hyphens.');
        const directory = path.join(root, 'unreal/Saved/Review', label);
        if (fs.existsSync(directory)) throw new Error(`Review directory already exists: ${directory}. Choose a new label to preserve the baseline.`);
        const cameraFile = path.resolve(root, process.argv[4] ?? 'scripts/unreal/review-cameras.json');
        env.DS_REVIEW_CAMERAS = cameraFile;
        prepareReview();
        fs.mkdirSync(directory, { recursive: true });
        const manifest = fs.readFileSync(cameraFile);
        fs.writeFileSync(path.join(directory, 'cameras.json'), manifest);
        const config = JSON.parse(manifest);
        const gpuArgs = ['--query-gpu=timestamp,name,driver_version,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw', '--format=csv'];
        const before = spawnSync('nvidia-smi', gpuArgs, { encoding: 'utf8' });
        if (before.status !== 0) throw new Error(`Cannot record GPU conditions: ${before.stderr}`);
        const metadata = {
            started: new Date().toISOString(), engine,
            consoleOverrides: process.env.DS_REVIEW_CVARS ?? '',
            qualityPreset: qualityName ?? 'engine default',
            hardwareRayTracingRequested: process.env.DS_REVIEW_HWRT === '1',
            engineVersion: JSON.parse(fs.readFileSync(path.join(engine, 'Engine/Build/Build.version'))),
            commit: spawnSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).stdout.trim(),
            workingTree: spawnSync('git', ['status', '--short'], { cwd: root, encoding: 'utf8' }).stdout,
            gpuBefore: before.stdout,
            computeAppsBefore: spawnSync('nvidia-smi', ['--query-compute-apps=pid,process_name,used_memory', '--format=csv'], { encoding: 'utf8' }).stdout,
        };
        fs.writeFileSync(path.join(directory, 'run.json'), JSON.stringify(metadata, null, 2));
        const gpuLog = fs.openSync(path.join(directory, 'gpu-conditions.csv'), 'w');
        const processLog = fs.openSync(path.join(directory, 'gpu-processes.log'), 'w');
        // Keep the engine's own log separate from child-process stdout (TraceServer
        // can interleave bytes with ProfileGPU tables and camera markers).
        const log = fs.openSync(path.join(directory, 'launcher.log'), 'w');
        const monitor = spawn('nvidia-smi', [...gpuArgs, '--loop-ms=500'], { stdio: ['ignore', gpuLog, gpuLog] });
        const processMonitor = spawn('nvidia-smi', ['pmon', '-s', 'um', '-d', '1', '-o', 'DT'],
            { stdio: ['ignore', processLog, processLog] });
        console.log(`Capturing ${config.cameras.length} cameras to ${directory}. Engine output: ${path.join(directory, 'engine.log')}`);
        try {
            run(editor, [project, config.map ?? '/Game/Maps/Residence', '-game', `-DSReview=${label}`,
                `-abslog=${path.join(directory, 'engine.log')}`,
                '-RenderOffscreen', '-ForceRes', `-ResX=${config.width}`, `-ResY=${config.height}`, '-windowed',
                ...(process.env.DS_REVIEW_HWRT === '1' ? ['-ini:Engine:[/Script/Engine.RendererSettings]:r.RayTracing=1,[/Script/Engine.RendererSettings]:r.SkinCache.CompileShaders=1,[ConsoleVariables]:r.Lumen.HardwareRayTracing=1'] : []),
                '-unattended', '-nosplash', '-nop4', '-nosound', '-csvGpuStats', '-csvCategories=Basic', '-csvCompression=0',
                `-ExecCmds=r.VSync 0,t.MaxFPS 0,r.AntiAliasingMethod 4,r.ScreenPercentage ${config.screenPercentage},r.DynamicRes.OperationMode 0,r.SecondaryScreenPercentage.GameViewport 100,r.ProfileGPU.ShowUI 0,${qualityCommands},${process.env.DS_REVIEW_CVARS ?? ''}`,
            ], { stdio: ['ignore', log, log] });
        } finally {
            monitor.kill(); processMonitor.kill();
            fs.closeSync(gpuLog); fs.closeSync(processLog); fs.closeSync(log);
            metadata.finished = new Date().toISOString();
            metadata.gpuAfter = spawnSync('nvidia-smi', gpuArgs, { encoding: 'utf8' }).stdout;
            fs.writeFileSync(path.join(directory, 'run.json'), JSON.stringify(metadata, null, 2));
        }
        if (!fs.existsSync(path.join(directory, 'complete.txt'))) throw new Error('Review did not finish; inspect engine.log.');
        const engineLog = fs.readFileSync(path.join(directory, 'engine.log'), 'utf8');
        const renderingFailures = engineLog.split(/\r?\n/).filter(line =>
            /\bError:|Ensure condition failed|Assertion failed|Failed to compile Material|Custom material .*missing input/.test(line));
        fs.writeFileSync(path.join(directory, 'validation.json'), JSON.stringify({
            valid: renderingFailures.length === 0, renderingFailures,
        }, null, 2));
        if (renderingFailures.length) throw new Error('Review contains rendering errors; inspect validation.json before using its images.');
        const summary = fs.openSync(path.join(directory, 'summary.json'), 'w');
        try {
            run('python', [path.join(root, 'scripts/unreal/summarize-profile.py'),
                ...config.cameras.map(camera => path.join(directory, `${camera.name}.csv`)),
                '--start', String(config.sampleStart), '--frames', String(config.sampleFrames), '--all-gpu',
                '--gpu-log', path.join(directory, 'engine.log')],
            { stdio: ['ignore', summary, 'inherit'] });
        } finally { fs.closeSync(summary); }
        console.log(`Review complete: ${directory}`);
        break;
    }
    case 'build':
        run('/bin/bash', [
            path.join(engine, 'Engine/Build/BatchFiles/Linux/Build.sh'),
            'DistantStarsEditor', 'Linux', 'Development', project,
            '-NoHotReload', '-MaxParallelActions=4', '-NoUBA'
        ]);
        break;
    case 'import-residence':
        importResidence();
        break;
    case 'prepare':
    case 'import-cat':
        run(editor + '-Cmd', [
            project, '-run=pythonscript',
            `-script=${path.join(root, 'scripts/unreal', operation === 'prepare' ? 'prepare-assets.py' : 'import-cat.py')}`,
            '-nullrhi', '-unattended', '-nosplash', '-nop4', '-nosound'
        ]);
        if (operation === 'prepare' && !fs.existsSync(path.join(root, 'unreal/Content/Scenes/Catalog.uasset'))) {
            importResidence();
        }
        break;
    case 'test':
        run(editor + '-Cmd', [
            // The mip-chain test needs a real RHI; cap the otherwise idle editor
            // so unit tests do not continuously consume the shared GPU. Editor
            // gizmos are irrelevant to these tests; omit their offscreen pass.
            project, '-RenderOffscreen', '-unattended', '-nosplash', '-nop4', '-nosound',
            '-ExecCmds=t.MaxFPS 30,ShowFlag.CompositeEditorPrimitives 0,ShowFlag.Grid 0,ShowFlag.ModeWidgets 0,ShowFlag.BillboardSprites 0,Automation RunTests DistantStars.Native; SoftQuit',
            `-ReportExportPath=${path.join(root, 'unreal/Saved/NativeTests')}`
        ]);
        break;
    case 'run':
        if (!fs.existsSync(path.join(root, 'unreal/Content/Web/index.html'))) {
            throw new Error('Run npm run build before starting Unreal.');
        }
        run(editor, [project, '-game', ...windowArgs]);
        break;
    case 'play': {
        const launcher = path.join(root, 'unreal/Packaged/Linux/DistantStars.sh');
        if (!fs.existsSync(launcher)) throw new Error('Run npm run unreal:package first.');
        run('/bin/sh', [launcher, ...windowArgs]);
        break;
    }
    case 'package':
        run('/bin/bash', [
            path.join(engine, 'Engine/Build/BatchFiles/RunUAT.sh'), 'BuildCookRun', `-project=${project}`,
            '-noP4', '-platform=Linux', '-clientconfig=Development', '-build', '-cook', '-stage', '-pak', '-archive',
            `-archivedirectory=${path.join(root, 'unreal/Packaged')}`
        ]);
        break;
    default:
        throw new Error('Usage: tool.mjs build|prepare|lighting|daylight-probe|cinematic|urbanism-plan|urbanism|urbanism-audit|city-fabric|minerva|architecture|architecture-warmup|architecture-audit|surfaces|materials|facades|sky|strategic|import-cat|import-residence|test|verify-assets|review-cameras|review [label]|run|package|play');
}
