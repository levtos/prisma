import { describe, expect, it } from 'vitest';
import { compatibleParent, kindLabel, kinds, type Kind, type Title } from './mediathek/data';

const title = (identity: string, media_kind: Kind, app_id = 'synthetic.film') => ({
  identity, media_kind, key: identity, scope: 'example', media_type: 'video', signal_type: 'title',
  catalog_id: 'example.titles', definition_version: 1, catalog_metadata: { app_id },
}) as unknown as Title;

describe('media kinds (#365)', () => {
  it('names every kind and reads one it does not know as unknown', () => {
    expect(kinds.map(kindLabel)).toContain('Porno');
    expect(kindLabel('hologram' as Kind)).toBe(kindLabel('unknown'));
  });

  it('lets a clip or trailer sit under its song or film, also from another app', () => {
    const film = title('film', 'movie');
    const song = title('song', 'music', 'synthetic.music');
    expect(compatibleParent(title('trailer', 'trailer', 'synthetic.video'), film)).toBe(true);
    expect(compatibleParent(title('bonus', 'bonus'), title('show', 'series'))).toBe(true);
    expect(compatibleParent(title('clip', 'music_video', 'synthetic.video'), song)).toBe(true);
    expect(compatibleParent(title('clip', 'music_video'), film)).toBe(false);
    expect(compatibleParent(title('trailer', 'trailer'), song)).toBe(false);
    expect(compatibleParent(song, film)).toBe(false);
  });
});
