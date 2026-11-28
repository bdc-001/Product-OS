/**
 * The motion effects library (`fx`). See core.ts for the contract. Groups: transitions (1-20), type (21-38), product UI
 * (39-55), shapes, backgrounds and logos (56-67), then the launch additions: shared-axis-z (68), fade-through (69),
 * line-reveal (70), device-frame (71). Motion tokens (easings, durations, stagger, settle spring) are in tokens.ts.
 * `catalog` lists every effect with its call, what it does, its flat-brand behaviour and a demo; `render` / `ready` draw
 * a Node tree into plain HTML.
 */
import type {EffectSpec} from './core';
import {transitionEffects} from './transitions';
import {typeEffects} from './type';
import {uiEffects} from './ui';
import {shapeEffects} from './shapes';

export * from './core';
export * from './tokens';
export * from './transitions';
export * from './type';
export * from './ui';
export * from './shapes';
export {render, ready} from './dom';

export const catalog: EffectSpec[] = [...transitionEffects, ...typeEffects, ...uiEffects, ...shapeEffects].sort((a, b) => a.n - b.n);
