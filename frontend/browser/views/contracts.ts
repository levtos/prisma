import type { View } from './view';

const LIST = '/contracts/list/all';
export const contractViews: View[] = [
  { key: 'vertraege', path: LIST, sees: 'Was möchtest du wissen?', light: true },
  { key: 'filter', path: LIST, sees: 'Verträge filtern', act: page => page.getByRole('button', { name: 'Filter', exact: true }).click() },
  { key: 'leer-suche', path: `${LIST}?q=Garten`, sees: 'Nichts gefunden' },
  { key: 'neu', path: '/contracts/new', sees: 'Woher kommt der Wert?' },
  { key: 'ohne', path: '/contracts/new/template', sees: 'Ohne Gerät beginnen' },
  { key: 'eingang', path: '/contracts/new/form?type=opening.single_contact%401', sees: 'Was soll ich prüfen?' },
];
