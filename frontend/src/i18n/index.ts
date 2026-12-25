import de from './de.json';

export type TranslationKey = keyof typeof de;
const translations: Record<string, string> = de;

/** Keys asked for without a text; the test setup lets every test fail that leaves one behind. */
export const missingTexts = new Set<string>();
/** One missing word is a fault to find, never a reason to hide the whole page around it (#345). */
function missing(key: string): string {
  if (!missingTexts.has(key)) console.error(`Missing translation: ${key}`);
  missingTexts.add(key);
  return translations['ux.word.missing']!;
}

/** German is the binding locale; the empty English catalog is a future extension. */
export function t(key: string, parameters: Record<string, unknown> = {}): string {
  const text = translations[key];
  if (text === undefined) return missing(key);
  return text.replace(/\{([a-zA-Z0-9_]+)\}/g, (placeholder, name: string) => name in parameters ? String(parameters[name]) : placeholder);
}

export function hasTranslation(key: string): boolean {
  return Object.hasOwn(translations, key);
}
