/** The one composition for model-written films: it hosts the film file the render script aliases as `@film`. */
import React, {useRef} from 'react';
import {AbsoluteFill, Composition, registerRoot, useCurrentFrame} from 'remotion';
import Film from '@film';
import {BrandProvider, StudioProvider, type FilmProps} from './runtime';
import {PlainBrandProvider, StyleProvider, isStyle, styleBrand} from './kit/styles';

/** Gives the kit the design system (tuned for the film's style), the style, check mode (props.check), the absolute frame,
 * the root element and the assets. */
const FilmRoot: React.FC<FilmProps> = (props) => {
  const frame = useCurrentFrame();
  const root = useRef<HTMLDivElement>(null);
  return (
    <PlainBrandProvider value={props.brand || {}}>
    <BrandProvider value={styleBrand(props.brand || {}, props.style)}>
      <StyleProvider value={isStyle(props.style) ? props.style : null}>
        <StudioProvider value={{check: props.check === true, frame, root, assets: props.assets || []}}>
          <AbsoluteFill ref={root}>
            <Film {...props} />
          </AbsoluteFill>
        </StudioProvider>
      </StyleProvider>
    </BrandProvider>
    </PlainBrandProvider>
  );
};

const Root: React.FC = () => (
  <Composition
    id="StudioFilm"
    component={FilmRoot}
    durationInFrames={300}
    fps={30}
    width={1920}
    height={1080}
    defaultProps={{} as FilmProps}
    calculateMetadata={({props}) => ({durationInFrames: props.durationInFrames, fps: props.fps, width: props.width, height: props.height})}
  />
);

registerRoot(Root);
