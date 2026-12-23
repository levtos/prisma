const listed = new Intl.ListFormat('de-DE', { type: 'conjunction' });
/** Names in quotes, because a name alone does not tell its article. */
export const nameList = (names: string[]) => listed.format(names.map(name => `„${name}“`));
