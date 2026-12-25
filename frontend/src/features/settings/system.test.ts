import { expect, it } from 'vitest';
import { lastSentText } from './system';

it('says the same about the last answer on every page, and "nothing yet" only when that is known (#345)', () => {
  const now = Date.parse('2027-12-21T08:23:00+01:00');
  const said = (sent: Parameters<typeof lastSentText>[0]) => ['ux.output.last', 'ux.connections.sent'].map(key => lastSentText(sent, key, now));
  expect(said('none')).toEqual(['Noch nichts gesendet', 'Noch nichts gesendet']);
  for (const unread of ['looking', 'failed'] as const) { const [first, second] = said(unread); expect(first).toBe(second); expect(first).not.toBe('Noch nichts gesendet'); }
  expect(said(now - 60_000)).toEqual([expect.stringMatching(/^Letzte Ausgabe .*08:22/), expect.stringMatching(/^Antworten gesendet .*08:22/)]);
});
