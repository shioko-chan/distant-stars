import type { Camera, Vec3 } from './math';
export interface NativeMesh {
    id: string;
    positions: number[];
    indices: number[];
    normals?: number[];
    uv?: number[];
    color?: string;
    texture?: string;
    unlit?: boolean;
    opacity?: number;
}
export interface NativeSphere {
    id: string;
    position: Vec3;
    radius: number;
    color: string;
    texture?: string;
    unlit?: boolean;
}
export interface NativeLine {
    id: string;
    points: Vec3[];
    color: string;
    width: number;
}
export type NativeObject = NativeMesh | NativeSphere | NativeLine;
export type SceneMode = 'residence' | 'galaxy' | 'system' | 'planet';
declare global {
    interface Window {
        ue?: {
            distantstars?: {
                submit(message: string): Promise<void>;
            };
        };
    }
}
export interface NativeEvent {
    type: 'ready' | 'scene-ready' | 'error' | 'player-action';
    version?: number;
    scene?: string;
    generation?: number;
    action?: string;
    target?: string;
    phase?: 'approaching' | 'seating' | 'companion' | 'complete';
    message?: string;
    captured?: boolean;
}
let generation: number | undefined;
let requestedScene: string | undefined;
let uploads = Promise.resolve();
export function send(message: object) { void window.ue?.distantstars?.submit(JSON.stringify(message)); }
export function enterScene(scene: string) {
    generation = undefined;
    requestedScene = scene;
    send({ type: 'enter-scene', scene });
}
export function listen(callback: (event: NativeEvent) => void) {
    const receive = (event: Event) => {
        const data = (event as CustomEvent<NativeEvent>).detail;
        if (data.type === 'scene-ready' && data.scene === requestedScene) generation = data.generation;
        callback(data);
    };
    window.addEventListener('distant-stars-native', receive);
    return () => window.removeEventListener('distant-stars-native', receive);
}
export function connect(callback: (event: NativeEvent) => void) {
    let timer: number;
    const dispose = listen(event => {
        if (event.type === 'ready') clearInterval(timer);
        callback(event);
    });
    const hello = () => send({ type: 'hello', version: 2 });
    timer = window.setInterval(hello, 500);
    hello();
    return () => { clearInterval(timer); dispose(); };
}
export function setCamera(camera: Camera) {
    if (generation !== undefined)
        send({ type: 'camera', generation, ...camera, width: window.innerWidth, height: window.innerHeight });
}

// DSG1: 16-byte LE header, UTF-8 descriptors padded to 4 bytes, then typed buffers.
// Bulk geometry never passes through the browser's JSON-to-UObject bridge.
function geometryPacket(type: string, epoch: number, objects: NativeObject[], remove: string[]) {
    let byteLength = 0;
    const buffers: (Float32Array | Uint32Array)[] = [];
    const span = (values: number[], indices = false) => {
        const buffer = indices ? new Uint32Array(values) : new Float32Array(values);
        const descriptor = { offset: byteLength, count: buffer.length };
        buffers.push(buffer); byteLength += buffer.byteLength;
        return descriptor;
    };
    const descriptors = objects.map(object => {
        if ('positions' in object) {
            const { positions, indices, normals, uv, ...material } = object;
            return { ...material, positions: span(positions), indices: span(indices, true),
                normals: normals && span(normals), uv: uv && span(uv) };
        }
        if ('points' in object) {
            const { points, ...material } = object;
            return { ...material, points: span(points.flat()) };
        }
        return object;
    });
    const metadata = new TextEncoder().encode(JSON.stringify({ type, generation: epoch, objects: descriptors, remove }));
    const start = Math.ceil((16 + metadata.length) / 4) * 4;
    if (metadata.length > 1024 * 1024 || start + byteLength > 64 * 1024 * 1024)
        throw new Error('场景几何数据超过单次传输上限');
    const packet = new ArrayBuffer(start + byteLength), header = new DataView(packet);
    [0x31475344, 1, metadata.length, byteLength].forEach((value, i) => header.setUint32(i * 4, value, true));
    new Uint8Array(packet, 16, metadata.length).set(metadata);
    let offset = start;
    for (const buffer of buffers) {
        new Uint8Array(packet, offset, buffer.byteLength).set(new Uint8Array(buffer.buffer));
        offset += buffer.byteLength;
    }
    return packet;
}
function geometry(type: string, objects: NativeObject[], remove: string[]) {
    const epoch = generation;
    if (epoch === undefined) return;
    uploads = uploads.then(async () => {
        if (epoch !== generation) return;
        const response = await fetch('/native/geometry', {
            method: 'POST', headers: { 'Content-Type': 'application/octet-stream' },
            body: geometryPacket(type, epoch, objects, remove),
        });
        if (!response.ok && response.status !== 409) throw new Error(await response.text());
    }).catch((error: unknown) => {
        if (epoch === generation) window.dispatchEvent(new CustomEvent('distant-stars-native', {
            detail: { type: 'error', message: error instanceof Error ? error.message : String(error) },
        }));
    });
}
export function updateObjects(objects: NativeObject[], remove: string[] = []) { geometry('objects', objects, remove); }
export function replaceObjects(objects: NativeObject[]) { geometry('replace-objects', objects, []); }
