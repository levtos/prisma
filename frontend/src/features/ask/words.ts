import { t } from '@/i18n';

/** Small German vocabulary for rooms and openings. A word that is not listed gets a neutral wording, never a guessed article. */
const IN_THE_F = /^(küche|garage|wohnung|diele|speisekammer|waschküche|werkstatt|sauna|einliegerwohnung)$/i;
const IN_THE_M = /^(bad|gäste-?bad|flur|büro|keller|garten|haus|gäste-?wc|wc|wintergarten|treppenhaus|kinderzimmer|\p{L}*zimmer|\p{L}*raum|\p{L}*flur|erdgeschoss|obergeschoss|dachgeschoss)$/iu;
const ON_THE_M = /^(balkon|dachboden|hof)$/i;
const ON_THE_F = /^(terrasse|loggia)$/i;

/** "im Bad", "in der Küche"; null when the right preposition is not known. */
export function placePhrase(place: string): string | null {
  const key = IN_THE_F.test(place) ? 'inF' : IN_THE_M.test(place) ? 'inM' : ON_THE_M.test(place) ? 'onM' : ON_THE_F.test(place) ? 'onF' : null;
  return key && t(`ux.place.${key}`, { place });
}
/** The place a name already carries: "Fenster in der Küche" → "in der Küche". */
export const placeInName = (name: string): string | null => /(?:^|\s)((?:im|in der|am|auf dem|auf der|unter dem|neben der)\s\S.*)$/i.exec(name)?.[1] ?? null;

export type Opening = { kind: 'window' | 'door' | 'gate' | 'flap'; the: string };
/** The noun an opening is named after, with its article. */
export function openingNoun(name: string): Opening | null {
  const word = /^[\p{L}-]+/u.exec(name)?.[0].toLocaleLowerCase('de') ?? '';
  const kind = word.endsWith('fenster') ? 'window' : word.endsWith('tür') ? 'door' : word.endsWith('tor') ? 'gate' : /(klappe|luke)$/.test(word) ? 'flap' : null;
  return kind && { kind, the: t(`ux.the.${kind}`, { name }) };
}
/** A reported device with its article ("der Kontakt in der Küche"); an unknown word is quoted instead. */
export function theThing(name: string): string {
  const word = /^[\p{L}-]+/u.exec(name)?.[0].toLocaleLowerCase('de') ?? '';
  const gender = /(kontakt|sensor|fühler|kalender|melder|schalter|fernseher|taster|messer|plan)$/.test(word) ? 'm' : /(telefon|handy|gerät|fenster|tablet|thermometer|tor)$/.test(word) ? 'n' : /(tür|klingel|kamera|lampe|uhr|steckdose|waage)$/.test(word) ? 'f' : null;
  return gender ? t(`ux.why.the.${gender}`, { name }) : t('ux.why.quoted', { name });
}
export const sentence = (text: string) => /^\p{Ll}\p{Lu}/u.test(text) ? text : text.charAt(0).toLocaleUpperCase('de') + text.slice(1);
