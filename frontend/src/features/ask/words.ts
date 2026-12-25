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

/** Words at the end of a name that repeat what the question asks anyway. */
const STATE_WORD = /(?:\s*[:–]\s*|\s+|-)(?:ist )?(?:an\/aus|an|aus|aktiv|läuft|lädt|laden|online|status|zustand|medienzustand|wiedergabezustand|wiedergabestatus|wiedergabe|eingeschaltet|verbunden|verbindung|in benutzung|benutzt|nutzung|strom|leistung|akku|akkustand|ladezustand)$/i;
export interface Thing { name: string; the: string | null; many: boolean }
/** The device a name is about, without the state it repeats: "Denon an" → "Denon", "HomePods-Wiedergabe" → "HomePods". */
export function thingOf(full: string): Thing {
  let name = full.trim();
  for (let next = name.replace(STATE_WORD, ''); next && next !== name; next = name.replace(STATE_WORD, '')) name = next;
  const word = /^[\p{L}-]+/u.exec(name)?.[0].toLocaleLowerCase('de') ?? '';
  const many = /^(homepods|lautsprecher|boxen|\p{L}*lampen|\p{L}*lichter|\p{L}*geräte|\p{L}*kopfhörer)$/u.test(word);
  const gender = many ? 'f' : /^apple ?tv/i.test(name) || /(telefon|handy|gerät|tablet|iphone|ipad|macbook|notebook|headset|licht|rollo|radio)$/.test(word) ? 'n'
    : /(maschine|playstation|konsole|switch|xbox|lampe|leuchte|steckdose|pumpe|heizung|kamera|waage|uhr|soundbar|dusche|leinwand)$/.test(word) ? 'f'
      : /(fernseher|computer|pc|laptop|verstärker|receiver|drucker|trockner|spüler|herd|ofen|beamer|projektor|schalter|lüfter|monitor|bildschirm|server|router|homepod|subwoofer|kühlschrank|staubsauger|akku)$/.test(word) ? 'm' : null;
  return { name, the: gender && t(`ux.why.the.${gender}`, { name }), many };
}
export const sentence = (text: string) => /^\p{Ll}\p{Lu}/u.test(text) ? text : text.charAt(0).toLocaleUpperCase('de') + text.slice(1);
