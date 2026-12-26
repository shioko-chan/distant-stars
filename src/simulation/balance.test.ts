import { describe, expect, it } from 'vitest';
import { annualStockUnits, annualTaxBase } from '../content/catalog';
import { decodeSave, encodeSave, SAVE_KEY } from '../persistence/save';
import { settleWorld } from './economy';
import { createWorld } from './generation';
import { HOME } from './locations';
import { getPlayerView } from './queries';
import type { Action, Directive, GameState, ShipKind, WorldState } from './types';
import { advanceMonths, applyAction, createGame, describeRelief, estimateRelief, replay } from './world';

const mars = 'sol-planet-3';
const distant = 'star-1-planet-1';

function act(s: GameState, action: Action) {
    const result = applyAction(s, action);
    expect(result.error).toBe('');
    return result.state;
}

function launch(kind: ShipKind, targetId = mars): Action {
    return { type: 'launch', originId: HOME, targetId, kind, risk: .5, goal: 'housing', authorization: 'adaptive' };
}

function order(kind: Directive['kind'], value: string, targetId = HOME): Action {
    return { type: 'directive', directive: { kind, value, targetId, district: 1, budget: 0, priority: 2, deadline: 4000, risk: .5, authorization: 'adaptive', after: 'maintain' } };
}

function supply(w: WorldState, months: number) {
    w.stock.food = w.stock.energy = annualStockUnits(w.population) * (months / 12);
}

function outpost() {
    const s = createGame();
    const system = s.systems[1];
    const w = createWorld(system, s.time, s.seed);
    let time = w.foundedAt + 5;
    return { w, settle() { const events = settleWorld(w, system, time); time += 1 / 12; return events; } };
}

describe('settlement and transport balance', () => {
    it('charges every construction and cargo batch at origin and lands that exact founding manifest', () => {
        const start = createGame(), before = start.worlds[HOME];
        const built = act(start, launch('colony')), ship = built.ships[0];
        expect(ship.passengers).toBe(24_000);
        expect(ship.cargo).toEqual({ food: 384, energy: 384, materials: 480, goods: 288, components: 96 });
        const after = built.worlds[HOME];
        for (const key of Object.keys(ship.cargo) as (keyof typeof ship.cargo)[]) {
            const hull = key === 'goods' ? 80 : key === 'components' ? 30 : 0;
            expect(before.stock[key] - after.stock[key]).toBe(ship.cargo[key] + hull);
        }
        expect(before.population - after.population).toBe(ship.passengers);
        expect(before.finance.balance - after.finance.balance).toBe(18_000);
        const landed = advanceMonths(built, Math.round((ship.arrivesAt - built.time) * 12));
        expect(landed.worlds[mars].stock).toEqual(ship.cargo);
        expect(landed.worlds[mars].population).toBe(ship.passengers);
        const freight = act(landed, launch('freighter')).ships.at(-1)!;
        expect(freight.cargo).toEqual({ food: 576, energy: 576, materials: 192, goods: 192, components: 48 });
        const migrants = act(landed, launch('passenger'));
        expect(migrants.ships.at(-1)!.passengers).toBe(6_000);
        expect(landed.worlds[HOME].population - migrants.worlds[HOME].population).toBe(6_000);
    });

    it('opens credit for the survivors of a risky strict landing', () => {
        const s = createGame();
        const built = act(s, { type: 'launch', originId: HOME, targetId: mars, kind: 'colony', risk: 0, goal: 'farm', authorization: 'strict' });
        const arrival = Math.round((built.ships[0].arrivesAt - built.time) * 12);
        const landed = advanceMonths(built, arrival);
        const w = landed.worlds[mars];
        expect(w.population).toBe(16_800);
        expect(w.cohorts.reduce((sum, c) => sum + c.size, 0)).toBe(w.population);
        expect(w.finance.limit).toBeCloseTo(17_748.11, 2);
        expect(advanceMonths(landed, 1).worlds[mars].finance.limit).toBe(w.finance.limit);
    });

    it('evacuates only surviving residents and spends local energy once', () => {
        const founded = advanceMonths(act(createGame(), launch('colony')), 50);
        const w = founded.worlds[mars];
        w.population = 3_000;
        w.cohorts.forEach(c => { c.size = 250; });
        w.stock.energy = 49;
        const insufficient = act(founded, order('evacuate', HOME, mars));
        expect(insufficient.orders.at(-1)!.status).toBe('rejected');
        expect(insufficient.worlds[mars].population).toBe(3_000);
        w.stock.energy = 50;
        const evacuated = act(founded, order('evacuate', HOME, mars));
        expect(evacuated.ships[0].passengers).toBe(3_000);
        expect(evacuated.worlds[mars].stock.energy).toBe(0);
        expect(evacuated.worlds[mars].population).toBe(0);
        expect(evacuated.worlds[mars].cohorts.every(c => c.size === 0)).toBe(true);
    });

    it('buffers a newly self-sufficient world through a single shortage and resets at six months', () => {
        const { w, settle } = outpost();
        supply(w, 12);
        expect(settle().map(e => e.title)).toContain('基础自持');
        supply(w, 3);
        expect(settle().some(e => e.title === '生存危机')).toBe(false);
        for (let episode = 0; episode < 2; episode++) {
            w.stock.energy = 0;
            expect(settle().map(e => e.title)).toContain('生存危机');
            expect([w.crisis, w.stage, w.policy]).toEqual([true, 2, 'ration']);
            supply(w, 4.5);
            const survivors = w.population;
            settle();
            expect(w.population).toBeGreaterThan(survivors);
            expect([w.crisis, w.stage]).toEqual([true, 2]);
            supply(w, 6);
            expect(settle().map(e => e.title)).toContain('恢复基础供给');
            expect([w.crisis, w.stage]).toEqual([false, 2]);
        }
    });

    it('recovers at exactly six months even when the conversion from batches rounds down', () => {
        for (const missingBatches of [.000001, 0]) {
            const { w, settle } = outpost();
            w.population = 24_031;
            w.cohorts.forEach(c => { c.size = w.population / w.cohorts.length; });
            w.crisis = true;
            w.stock.energy = annualStockUnits(w.population) * 6 / 12 - missingBatches;
            settle();
            expect(w.crisis).toBe(missingBatches > 0);
        }
    });

    it.each([{ interval: [] }, { interval: [4.5] }])('demotes once per crisis with intervening stocks $interval', ({ interval }) => {
        const { w, settle } = outpost();
        w.stage = 3;
        supply(w, 2);
        settle();
        expect(w.stage).toBe(3);
        for (const months of interval) {
            supply(w, months);
            settle();
            expect(w.stage).toBe(3);
        }
        supply(w, 2);
        expect(settle().map(e => e.title)).toContain('失去基础自持');
        expect(w.stage).toBe(1);
        supply(w, 2);
        expect(settle().map(e => e.title)).not.toContain('失去基础自持');
        supply(w, 6);
        expect(settle().map(e => e.title)).toContain('恢复基础供给');
        supply(w, 11.99);
        settle();
        expect(w.stage).toBe(1);
        supply(w, 12);
        expect(settle().map(e => e.title)).toContain('基础自持');
    });

    it('keeps the home stage and the immediate population failure threshold during a shortage', () => {
        const s = createGame(), home = s.worlds[HOME];
        home.crisis = true;
        supply(home, 0);
        settleWorld(home, s.systems[0], s.time);
        expect([home.crisis, home.stage]).toEqual([true, 5]);
        const { w, settle } = outpost();
        w.stage = 2;
        w.population = 999;
        w.cohorts.forEach(c => { c.size = w.population / w.cohorts.length; });
        supply(w, 0);
        expect(settle().map(e => e.title)).toContain('前哨失去延续能力');
        expect(w.stage).toBe(-1);
    });

    it('requires local production of both essentials even with a full cargo hold', () => {
        for (const lacking of ['food', 'energy'] as const) {
            const { w, settle } = outpost();
            supply(w, 48);
            if (lacking === 'food') {
                w.ecology = 3;
                w.districts.forEach(d => { d.zone = 'reserve'; });
            } else {
                w.tech.ecology = 4;
                w.districts.forEach(d => { d.zone = 'science'; d.progress = 100; });
            }
            const before = { ...w.stock };
            settle();
            expect(w.stock[lacking]).toBeLessThan(before[lacking]);
            const other = lacking === 'food' ? 'energy' : 'food';
            expect(w.stock[other]).toBeGreaterThan(before[other]);
            expect(w.crisis).toBe(false);
            expect(w.stage).toBe(1);
        }
    });

    it('counts actual surface construction power when evaluating self-sufficiency', () => {
        const quiet = outpost(), building = outpost();
        building.w.surface.push({
            kind: 'road', zone: 'housing', width: .0001, points: [[1, 0, 0], [Math.cos(.001), Math.sin(.001), 0]],
            id: 'road', cost: 20_000, progress: 0, spent: 0, status: '施工中',
        });
        const before = building.w.stock.energy;
        quiet.settle();
        building.settle();
        expect(quiet.w.stage).toBe(2);
        expect(building.w.surface[0].spent).toBeGreaterThan(0);
        expect(building.w.stock.energy).toBeLessThan(before);
        expect(building.w.stage).toBe(1);
    });

    it('shows a late route in the received five-year report without ordering a ship or spending credits', () => {
        const s = createGame(), sys = s.systems[1];
        const w = createWorld(sys, s.time, s.seed);
        s.worlds[distant] = w;
        const intel = s.intel[distant];
        intel.level = 'colonized';
        intel.observedAt = s.time - Math.ceil(sys.distance * 12) / 12;
        const report = intel.worldSnapshot = structuredClone(w);
        supply(w, 0);
        supply(report, 18);
        const enabled = act(s, { type: 'route', targetId: distant, enabled: true });
        const panelEstimate = (state: GameState) => {
            const view = getPlayerView(state);
            return estimateRelief(view.time, view.systems, view.worlds[HOME], view.intel[distant], view.ships)!;
        };
        const first = advanceMonths(enabled, 1), forecast = panelEstimate(first);
        expect([forecast.observedMonths, forecast.dispatchMonths, forecast.marginMonths]).toEqual([18, 72, -3433]);
        expect(describeRelief(forecast)).toContain('缺口 3433.0 个月');
        const receiptMonth = 60 + Math.ceil(sys.distance * 12);
        const received = advanceMonths(enabled, receiptMonth);
        const control = advanceMonths(s, receiptMonth);
        expect(received.routes).toContain(distant);
        expect(received.ships).toHaveLength(0);
        expect(received.orders).toHaveLength(0);
        expect(received.worlds[HOME].finance.balance).toBe(control.worlds[HOME].finance.balance);
        expect(received.worlds[HOME].stock).toEqual(control.worlds[HOME].stock);
        const text = describeRelief(panelEstimate(received));
        expect(text).toContain('缺口');
        expect(text).toContain('手动批准货船');
        expect(received.messages.find(m => m.title === '地方五年报告')?.body).toContain(text);
    });

    it('keeps the two-year dispatch floor when a delivery covers only 18 months', () => {
        const s = createGame(), w = createWorld(s.systems[1], s.time, s.seed);
        w.population = 96_000;
        const intel = s.intel[distant];
        intel.worldSnapshot = w;
        expect(estimateRelief(s.time, s.systems, s.worlds[HOME], intel, [])!.dispatchMonths).toBe(24);
    });

    it('includes build, flight and report age in the stock deadline and preserves pending receipts', () => {
        const s = createGame(), sys = s.systems[1];
        const w = createWorld(sys, s.time, s.seed), intel = s.intel[distant];
        s.worlds[distant] = w;
        Object.assign(intel, { observedAt: s.time - 3, worldSnapshot: structuredClone(w) });
        const estimate = (state: GameState) => estimateRelief(state.time, state.systems, state.worlds[HOME], state.intel[distant], state.knownShips)!;
        const forecast = estimate(s);
        expect(forecast.ageMonths).toBe(36);
        expect(forecast.untilArrival).toBe(24 + Math.ceil(sys.distance / .008 * 12));
        expect(forecast.marginMonths).toBe(48 - 36 - forecast.untilArrival);
        expect(describeRelief(forecast)).toContain('赶不上库存保障期限');
        const ordered = act(s, launch('freighter', distant));
        expect(s.worlds[HOME].finance.balance - ordered.worlds[HOME].finance.balance).toBe(5000);
        expect(ordered.ships[0].arrivesAt).toBe(s.time + forecast.untilArrival / 12);
        const observed = advanceMonths(ordered, 60);
        expect(observed.messages.some(m => m.title === '地方五年报告')).toBe(false);
        const received = advanceMonths(observed, Math.ceil(sys.distance * 12));
        const report = received.messages.find(m => m.title === '地方五年报告')!;
        expect(report.body).toContain(describeRelief(estimate(received)));
        const atPort = advanceMonths(received, Math.round((ordered.ships[0].arrivesAt - received.time) * 12));
        expect(atPort.ships[0].status).toBe('arrived');
        expect(atPort.knownShips[0].status).toBe('outbound');
        expect(estimate(atPort).untilArrival).toBe(0);
        expect(describeRelief(estimate(atPort))).toContain('尚待回执');
        const confirmed = advanceMonths(atPort, Math.ceil(sys.distance * 12));
        expect(confirmed.knownShips[0].status).toBe('arrived');
        expect(estimate(confirmed).pending).toBeUndefined();
    });

    it('dispatches a Mars freighter while the confirmed stores still cover its entire journey', () => {
        const s = advanceMonths(createGame(), 116), w = createWorld(s.systems[0], s.time, s.seed, false, 'housing', mars);
        supply(w, 27);
        w.stability = 35;
        w.districts.forEach(d => { d.zone = 'science'; d.progress = 100; });
        s.worlds[mars] = w;
        s.intel[mars].worldSnapshot = structuredClone(w);
        const enabled = act(s, { type: 'route', targetId: mars, enabled: true });
        const estimate = estimateRelief(enabled.time, enabled.systems, enabled.worlds[HOME], enabled.intel[mars], [])!;
        expect([estimate.dispatchMonths, estimate.untilArrival, estimate.marginMonths]).toEqual([28, 25, 2]);
        const approved = advanceMonths(enabled, 1);
        expect(approved.ships[0].launchedAt).toBe(approved.time);
        expect(Math.round((approved.ships[0].arrivesAt - s.time) * 12)).toBe(26);
        const arrived = advanceMonths(approved, 25), control = advanceMonths(s, 26);
        expect(arrived.ships).toHaveLength(1);
        expect(arrived.ships[0].status).toBe('arrived');
        expect(arrived.worlds[mars].stock.energy - control.worlds[mars].stock.energy).toBeCloseTo(approved.ships[0].cargo.energy);
        expect(arrived.messages.some(m => m.title === '生存危机' && m.systemId === 'sol')).toBe(false);
    });

    it.each([[25.99, 0], [26, 1], [29, 0]])('checks the latest confirmed Mars stocks (%s months) at the dispatch boundary', (months, ships) => {
        const s = createGame(), w = createWorld(s.systems[0], s.time, s.seed, false, 'housing', mars);
        supply(w, months);
        s.worlds[mars] = w;
        s.intel[mars].worldSnapshot = structuredClone(w);
        const enabled = act(s, { type: 'route', targetId: mars, enabled: true });
        // At the first review the received stock is one month old, with a 25-month lead and a 29-month dispatch line.
        supply(enabled.worlds[mars], 27);
        expect(advanceMonths(enabled, 1).ships).toHaveLength(ships);
    });

    it('replays a distant route from exploration through explicit late dispatch and reloads it in flight', () => {
        function waitForReceipt(s: GameState) {
            const eta = s.ships.at(-1)!.arrivesAt + s.systems[1].distance;
            return advanceMonths(s, Math.ceil((eta - s.time) * 12));
        }
        const surveyed = waitForReceipt(act(createGame(), launch('probe', distant)));
        const founded = waitForReceipt(act(surveyed, launch('colony', distant)));
        const route = act(founded, { type: 'route', targetId: distant, enabled: true });
        const reviewed = advanceMonths(route, 30);
        expect(reviewed.ships.some(ship => ship.kind === 'freighter')).toBe(false);
        const ordered = act(reviewed, launch('freighter', distant));
        const outbound = advanceMonths(ordered, 30);
        expect(outbound.knownShips.at(-1)).toMatchObject({ kind: 'freighter', status: 'outbound' });
        expect(decodeSave(encodeSave(outbound))).toEqual(outbound);
        expect(replay(outbound.seed, outbound.actions, outbound.tick)).toEqual(outbound);
    });

    it('reserves two founding cohorts for the charter review and suspends dispatch in crisis', () => {
        function review(population: number, crisis = false) {
            const s = createGame(), sys = s.systems[1];
            const w = createWorld(sys, s.time, s.seed);
            Object.assign(w, { population, charter: true, spaceport: 100, industry: 40, crisis });
            w.cohorts.forEach(c => { c.size = population / w.cohorts.length; });
            w.tech.propulsion = 1;
            supply(w, crisis ? 4 : 48);
            s.worlds[distant] = w;
            s.tick = 119;
            s.time += s.tick / 12;
            return advanceMonths(s, 1).ships;
        }
        expect(review(47_900)).toHaveLength(0);
        expect(review(48_000)[0].kind).toBe('probe');
        expect(review(48_000, true)).toHaveLength(0);
    });

    it('charges local hub and orbital inputs at the stated industrial thresholds', () => {
        const s = createGame(), w = s.worlds[HOME];
        w.stock.goods = 19;
        expect(act(s, order('hub', 'rail')).orders.at(-1)!.status).toBe('rejected');
        w.stock.goods = 20;
        const hub = act(s, order('hub', 'rail')).worlds[HOME];
        expect([hub.districts[1].hub, hub.stock.goods]).toEqual([true, 0]);
        w.spaceport = 0;
        w.stock.components = 50;
        w.industry = 19;
        expect(act(s, order('project', 'spaceport')).orders.at(-1)!.status).toBe('rejected');
        w.industry = 20;
        w.stock.components = 49;
        expect(act(s, order('project', 'spaceport')).orders.at(-1)!.status).toBe('rejected');
        w.stock.components = 50;
        const orbital = act(s, order('project', 'spaceport')).worlds[HOME];
        expect([orbital.spaceport, orbital.stock.components]).toEqual([1, 0]);
    });

    it('calibrates month-one fiscal scale, concave taxation and opening credit', () => {
        const s = createGame();
        const month = (tax: number) => advanceMonths(act(s, order('budget', String(tax))), 1).worlds[HOME];
        const low = month(.05), standard = month(.22), high = month(.5);
        expect(standard.finance.revenue).toBeCloseTo(2128.00, 2);
        expect(low.finance.revenue / standard.finance.revenue).toBeCloseTo(.32916, 5);
        expect(high.finance.revenue / standard.finance.revenue).toBeCloseTo(1.85102, 5);
        expect(low.support).toBeGreaterThan(standard.support);
        expect(high.support).toBeLessThan(standard.support);
        expect(standard.finance.limit).toBe(s.worlds[HOME].finance.limit);
        const { w, settle } = outpost();
        const openingCredit = w.finance.limit;
        settle();
        expect(w.finance.revenue).toBeCloseTo(549.39, 2);
        expect(w.finance.limit).toBe(openingCredit);
        expect(openingCredit).toBeCloseTo(19_228.78, 2);
    });

    it('increases revenue with population and leaves working credit for an early deficit', () => {
        const bases = [0, 1000, 16_800, 24_000, 48_000, 1_000_000, 12.4e9].map(annualTaxBase);
        expect(bases[0]).toBe(0);
        expect(bases.every((v, i) => i === 0 || v > bases[i - 1])).toBe(true);
        const { w, settle } = outpost();
        Object.assign(w.finance, { balance: 0, debt: 14_670, tax: .05 });
        settle();
        expect(w.finance.debt).toBeCloseTo(14_670 + (w.finance.expenses - w.finance.revenue) / 12);
        expect(w.finance.debt).toBeLessThan(w.finance.limit);
        expect(w.finance.budget).toBe(1);
    });

    it('applies the configured disaster damage, losses and report to the same review month', () => {
        const s = createGame();
        s.tick = 599;
        s.time += s.tick / 12;
        s.systems[0].risk = 0;
        const control = advanceMonths(s, 1).worlds[HOME];
        s.systems[0].risk = 1;
        s.rngState = 0; // First draw is below the risk after ecology and defense.
        const hit = advanceMonths(s, 1), w = hit.worlds[HOME];
        expect(w.districts.filter(d => d.damage === 40 && d.ruins === 40)).toHaveLength(1);
        expect(w.stock.goods).toBe(control.stock.goods * .9);
        expect(w.ecology).toBe(control.ecology - 2);
        expect(hit.messages.at(-1)?.cause).toContain('损坏增加 40%，工业品损失 10%');
    });

    it('preserves v3 round-trips and enforces the replay content boundary', () => {
        const s = act(createGame(), launch('colony'));
        expect([SAVE_KEY, s.version, s.contentVersion]).toEqual(['distant-stars-save-v3', 3, '0.8.2']);
        expect(decodeSave(encodeSave(s))).toEqual(s);
        expect(() => decodeSave(encodeSave({ ...s, contentVersion: '0.8.1' }))).toThrow('存档版本不匹配');
    });
});
