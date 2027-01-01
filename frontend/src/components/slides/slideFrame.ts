import type { SlideDraft } from '../../types/slides';

export const getFrameClassName = (slide: SlideDraft): string => {
  if (slide.slide_type === 'title') return 'slides-preview__frame--title';
  return slide.layout === 'section' || slide.layout === 'discussion' ? `slides-preview__frame--${slide.layout}` : '';
};
