/** Recover missing authoring semantics from the exact source of the legacy export.
 * Three.js is an offline dev dependency; none of this enters the running UI.
 * Geometry + PBR fingerprints identify materials, never their array positions.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { createServer } from 'vite';
import * as THREE from 'three';

const root = path.resolve(import.meta.dirname, '../..');
const dataRoot = path.join(root, 'unreal/Content/SceneData');
const scene = JSON.parse(fs.readFileSync(path.join(dataRoot, 'residence.json')));
const bytes = fs.readFileSync(path.join(dataRoot, 'residence.bin'));
const sourceRoot = path.join(root, 'unreal/Saved/SurfaceAuthoring');
// Recover named room materials and their normal scales from constructor declarations.
// Match their PBR signature; the old export omitted names and normalScale.
const roomSource = execFileSync('git', ['show', `${scene.sourceCommit}:src/presentation/bridgeScene.ts`], { cwd: root, encoding: 'utf8' });
const roomMaterials = [];
for (const match of roomSource.matchAll(/const (\w+) = new THREE\.Mesh(?:Standard|Physical)Material\((\{[^\n]+\})\);/g)) {
    const color = match[2].match(/color: '(#[a-fA-F0-9]+)'/);
    const normal = match[2].match(/normalScale: new THREE.Vector2\(([.\d]+),/);
    if (!color || !normal) continue;
    roomMaterials.push({ name: match[1], color: new THREE.Color(color[1]).toArray(),
        roughness: Number(match[2].match(/roughness: ([.\d]+)/)?.[1] ?? 1),
        metalness: Number(match[2].match(/metalness: ([.\d]+)/)?.[1] ?? 0), normalStrength: Number(normal[1]) });
}
const materialSemantics = scene.materials.map(material => {
    const matches = roomMaterials.filter(room => room.color.every((c, i) => Math.abs(c - material.color[i]) < 1e-6)
        && room.roughness === material.roughness && room.metalness === material.metalness);
    if (matches.length > 1) throw new Error('Ambiguous room material PBR signature');
    return { ...material, name: material.name || matches[0]?.name || material.projection || '',
        normalStrength: matches[0]?.normalStrength ?? 1 };
});
fs.writeFileSync(path.join(dataRoot, 'material-semantics.json'), JSON.stringify({version: 1,
    sourceCommit: scene.sourceCommit, materials: materialSemantics}, null, 2) + '\n');
const files = ['presentation/habitatShell.ts', 'presentation/cityGreenery.ts',
    'presentation/habitatFrame.ts', 'presentation/cityLandUse.ts',
    'presentation/proceduralSurface.ts', 'simulation/rng.ts'];
for (const file of files) {
    const destination = path.join(sourceRoot, file);
    fs.mkdirSync(path.dirname(destination), { recursive: true });
    fs.writeFileSync(destination, execFileSync('git', ['show', `${scene.sourceCommit}:src/${file}`], { cwd: root }));
}
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
function geometryKey(parts) {
    const digest = crypto.createHash('sha256');
    for (const i of [0, 1, 3]) digest.update(parts[i] ?? Buffer.alloc(0));
    return digest.digest('hex');
}
const attributes = ['positions', 'normals', 'uv', 'indices'];
const sourcePart = (mesh, name) => mesh[name] ? bytes.subarray(mesh[name].offset, mesh[name].offset + mesh[name].count * 4) : null;
const lookup = new Map();
for (const mesh of scene.meshes) {
    const key = geometryKey(attributes.map(name => sourcePart(mesh, name)));
    lookup.set(key, [...lookup.get(key) ?? [], mesh]);
}
const server = await createServer({ root, configFile: false, optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true } });
try {
    const shell = await server.ssrLoadModule(path.join(sourceRoot, 'presentation/habitatShell.ts'));
    const greenery = await server.ssrLoadModule(path.join(sourceRoot, 'presentation/cityGreenery.ts'));
    const groups = [shell.createHabitatShell({ value: 0 }).group, greenery.createCityGreenery({ value: 0 })];
    const materials = new Map(), meshes = new Map(), chunks = [];
    let offset = 0;
    for (const group of groups) group.traverse(object => {
        if (!object.isMesh || Array.isArray(object.material)) return;
        const material = object.material, pattern = material.customProgramCacheKey();
        if (!/^(habitat-|city-(park|lake|farm)|vertical-farm)/.test(pattern)) return;
        const geometry = object.geometry;
        const parts = ['position', 'normal', 'uv'].map(name => {
            const attribute = geometry.getAttribute(name);
            return attribute ? Buffer.from(new Float32Array(attribute.array).buffer) : null;
        });
        parts.push(Buffer.from(new Uint32Array(geometry.index?.array ?? Array.from({ length: geometry.getAttribute('position').count }, (_, i) => i)).buffer));
        const candidates = (lookup.get(geometryKey(parts)) ?? []).filter(mesh => mesh.materials.length === 1 && (() => {
            const source = scene.materials[mesh.materials[0]];
            return source.color.every((c, i) => Math.abs(c - material.color.toArray()[i]) < 1e-6)
                && Math.abs(source.roughness - material.roughness) < 1e-6
                && Math.abs(source.metalness - material.metalness) < 1e-6;
        })());
        if (candidates.length !== 1) throw new Error(`${object.name}: expected one geometry/material match, got ${candidates.length}`);
        const originalUv = sourcePart(candidates[0], 'uv');
        const recoveredUv = parts[2];
        if (originalUv?.length !== recoveredUv?.length) throw new Error('UV layout changed');
        for (let i = 0; i < originalUv.length; i += 4) {
            if (Math.abs(originalUv.readFloatLE(i) - recoveredUv.readFloatLE(i)) > .05)
                throw new Error(`${object.name}: UVs differ by more than five centimetres`);
        }
        const source = candidates[0], materialId = source.materials[0];
        if (materials.has(materialId) && materials.get(materialId).pattern !== pattern) throw new Error('Conflicting pattern identity');
        materials.set(materialId, { id: materialId, pattern, side: material.side, name: pattern });
        if (meshes.has(source.id)) return;
        const edges = Buffer.from(new Float32Array(geometry.getAttribute('patternEdge')?.array ?? geometry.getAttribute('position').count).buffer);
        chunks.push(edges);
        meshes.set(source.id, { id: source.id, name: object.name, pattern, geometryHash: geometryKey(parts),
            patternEdge: { offset, count: edges.length / 4 } });
        offset += edges.length;
    });
    const patterns = [...new Set([...materials.values()].map(m => m.pattern))];
    if (patterns.length !== 6) throw new Error(`Expected six distinct source patterns, got ${patterns.join(', ')}`);
    const binary = Buffer.concat(chunks);
    const manifest = { version: 1, sourceCommit: scene.sourceCommit,
        sourceGeometrySha256: hash(bytes), edgeSha256: hash(binary),
        sourceFiles: Object.fromEntries(files.map(file => [file, hash(fs.readFileSync(path.join(sourceRoot, file)))])),
        materials: [...materials.values()], meshes: [...meshes.values()] };
    fs.writeFileSync(path.join(dataRoot, 'surfaces.bin'), binary);
    fs.writeFileSync(path.join(dataRoot, 'surfaces.json'), JSON.stringify(manifest, null, 2) + '\n');
    console.log(`Exported ${patterns.length} patterns, ${meshes.size} meshes, ${binary.length} edge bytes from ${scene.sourceCommit}.`);
} finally { await server.close(); }
