import { useEffect, useState, type RefObject } from 'react';

// Zeigt ein Element im Vollbild. Esc beendet es im Browser selbst, ohne den Dialog dahinter zu schließen.
export function useFullscreen<T extends HTMLElement>(elementRef: RefObject<T>) {
  const [isFullscreen, setIsFullscreen] = useState(false);

  useEffect(
    function followFullscreenState() {
      function handleChange(): void {
        setIsFullscreen(document.fullscreenElement !== null && document.fullscreenElement === elementRef.current);
      }

      document.addEventListener('fullscreenchange', handleChange);
      return () => document.removeEventListener('fullscreenchange', handleChange);
    },
    [elementRef]
  );

  async function toggleFullscreen(): Promise<void> {
    try {
      if (isFullscreen) {
        await document.exitFullscreen();
      } else {
        await elementRef.current?.requestFullscreen();
        // Sonst bliebe der Knopf fokussiert und die Navigation vor der Folie sichtbar.
        elementRef.current?.focus();
      }
    } catch (error) {
      console.error('Vollbild nicht möglich:', error);
    }
  }

  // Safari am iPhone kennt kein Vollbild für einzelne Elemente.
  return { isSupported: document.fullscreenEnabled === true, isFullscreen, toggleFullscreen };
}
