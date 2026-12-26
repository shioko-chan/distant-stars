import { connect, enterScene, send } from './bridge';
export type ArrivalPhase = 'approaching' | 'seating' | 'companion' | 'complete';

/** Residence transforms, animation and input are owned entirely by the streamed UE level. */
export function createResidence(host: HTMLDivElement, callbacks: {
    onReady: () => void;
    onError: (message: string) => void;
    onMouseLook: (captured: boolean) => void;
    onPhase: (phase: ArrivalPhase) => void;
    onComplete: () => void;
}) {
    let active = false, opened = false, ready = false, departing = false;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    const action = (name: string) => { if (active && ready) send({ type: 'scene-action', scene: 'residence', action: name }); };
    const preferences = () => { if (active && ready) send({ type: 'game-state', scene: 'residence', reducedMotion: reduced.matches }); };
    const close = connect(event => {
        if (!active) return;
        if (event.type === 'ready' && !opened) { opened = true; enterScene('residence'); }
        if (event.type === 'scene-ready' && event.scene === 'residence') {
            ready = true; preferences(); callbacks.onReady();
        }
        if (event.type === 'player-action' && event.scene === 'residence') {
            if (event.action === 'mouse-capture') callbacks.onMouseLook(Boolean(event.captured));
            if (event.action === 'arrival-phase' && event.phase) callbacks.onPhase(event.phase);
            if (event.action === 'entered-console') { active = false; callbacks.onComplete(); }
        }
        if (event.type === 'error') callbacks.onError(event.message ?? 'Unreal 居所载入失败');
    });
    const unavailable = setTimeout(() => { if (active && !window.ue?.distantstars)
        callbacks.onError('请从 Unreal 客户端启动此分支。独立浏览器版本位于 web 分支。'); }, 1800);
    const enter = (event: PointerEvent) => { if (event.button === 0 && !departing) action('resume'); };
    host.addEventListener('pointerdown', enter);
    reduced.addEventListener('change', preferences);
    return {
        start() { departing = true; action('depart'); },
        skip() { action('skip'); },
        setActive(value: boolean) {
            if (value === active) return;
            active = value;
            if (value) { opened = false; ready = false; departing = false; send({ type: 'hello', version: 2 }); }
        },
        dispose() { active = false; clearTimeout(unavailable); close(); host.removeEventListener('pointerdown', enter); reduced.removeEventListener('change', preferences); },
    };
}
