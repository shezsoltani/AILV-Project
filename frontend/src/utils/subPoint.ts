// Ein Stichpunkt mit "- " am Anfang ist ein Unterpunkt des vorherigen.
// Gleiche Regel wie in backend/app/services/slide_text.py
const PREFIX = '- ';

export const isSubPoint = (bullet: string): boolean => bullet.startsWith(PREFIX);

export const getPointText = (bullet: string): string => (isSubPoint(bullet) ? bullet.slice(PREFIX.length) : bullet);

export const toPoint = (text: string, subPoint: boolean): string => (subPoint ? `${PREFIX}${text}` : text);
