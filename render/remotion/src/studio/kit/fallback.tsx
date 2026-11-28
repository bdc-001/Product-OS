/**
 * The scene the film shell shows when a model-written scene crashes while rendering (its error boundary): the style's
 * ground, the row's on-screen words (or the first words of its narration) as one big line, and the captions. A plain
 * shot keeps the film rendering; the reviews then see it and send the scene back.
 */
import React from 'react';
import {AbsoluteFill} from 'remotion';
import type {Scene} from '../runtime';
import {StyleStage} from './styles';
import {LineReveal} from './motion';
import {Caption} from './type';

export const SafeScene: React.FC<{scene: Scene}> = ({scene}) => {
  const words = (scene.onScreen || (scene.narration || '').split(/\s+/).slice(0, 5).join(' ')).trim();
  return (
    <AbsoluteFill>
      <StyleStage>
        {words ? <div style={{position: 'absolute', left: 160, right: 160, top: 420}}><LineReveal lines={[words]} at={0} size={96} /></div> : null}
      </StyleStage>
      <Caption scene={scene} />
    </AbsoluteFill>
  );
};
