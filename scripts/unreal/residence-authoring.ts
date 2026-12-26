/** One-time migration metadata. Not loaded or bundled by the running UI. */
import fs from 'node:fs';
import { solarScene } from '../../src/presentation/native/astronomy';
import { sampleBridgeMotion, BRIDGE_MOTION_DURATION, CAMERA_START_POSITION, CAT_START_POSITION } from '../../src/presentation/bridgeMotion';
import { ROOM_BOUNDS, ROOM_OBSTACLES, ROOM_PLAYER_RADIUS } from '../../src/presentation/roomCollision';
import { HABITAT_ANGULAR_SPEED } from '../../src/presentation/habitatFrame';
import gait from '../../src/content/catGait.json';
const sky = solarScene(0).filter(body => 'radius' in body);
const earth = sky.find(body => body.id === 'sky:earth')!;
const frames = Array.from({length: 160}, (_, i) => {
    const time = i / 159 * BRIDGE_MOTION_DURATION;
    return {time, ...sampleBridgeMotion(time)};
});
fs.writeFileSync('unreal/Content/SceneData/authoring.json', JSON.stringify({
    room: { bounds: ROOM_BOUNDS, obstacles: ROOM_OBSTACLES, radius: ROOM_PLAYER_RADIUS, position: CAMERA_START_POSITION },
    cat: {position: CAT_START_POSITION, scale: gait.modelScale, speed: gait.stride * gait.modelScale / gait.duration},
    arrival: frames,
    sky, earth: earth.position,
    period: 2 * Math.PI * Math.sqrt(Math.hypot(...earth.position) ** 3 / 398600.4418),
    angularSpeed: HABITAT_ANGULAR_SPEED,
}));
