import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/form';
import { Notice } from '@/components/ui/layout';
import { t } from '@/i18n';
import { uuid } from '@/lib/uuid';
import { refusalText } from './server';
import type { ToolFolder, useToolFolders } from './toolFolders';

export type FolderEdit = { folder?: ToolFolder; file?: string; fileName?: string };

export function ToolFolderDialog({ edit, list, close }: {
  edit: FolderEdit;
  list: ReturnType<typeof useToolFolders>;
  close: () => void;
}) {
  const [version] = useState(list.version);
  const [name, setName] = useState(edit.folder?.name ?? '');
  const [chosen, setChosen] = useState(() => list.items.filter(folder => edit.file && folder.files.includes(edit.file)).map(folder => folder.id));
  const [error, setError] = useState('');
  const clean = name.trim();
  const taken = list.items.some(folder => folder.id !== edit.folder?.id && folder.name.toLocaleLowerCase('de') === clean.toLocaleLowerCase('de'));
  const changed = edit.file
    ? list.items.some(folder => chosen.includes(folder.id) !== folder.files.includes(edit.file!))
    : !!clean && !taken && clean !== edit.folder?.name;
  const stale = version !== list.version;

  const save = async () => {
    const file = edit.file;
    const items = file
      ? list.items.map(folder => {
        const already = folder.files.includes(file);
        const keep = chosen.includes(folder.id);
        if (already === keep) return folder;
        return { ...folder, files: keep ? [...folder.files, file] : folder.files.filter(ref => ref !== file) };
      })
      : edit.folder
        ? list.items.map(folder => folder.id === edit.folder?.id ? { ...folder, name: clean } : folder)
        : [...list.items, { id: uuid(), name: clean, files: [] }];
    try {
      await list.save.mutateAsync({ version, items });
      close();
    } catch (failure) {
      setError(refusalText(failure));
    }
  };

  return <Dialog open onOpenChange={open => { if (!open && !list.save.isPending) close(); }}
    title={t(edit.file ? 'ux.tools.folder.assign' : edit.folder ? 'ux.tools.folder.rename' : 'ux.tools.folder.new')}
    description={edit.fileName}
    footer={<Button variant="primary" type="submit" form="tool-folder-edit" disabled={!changed || stale || list.save.isPending}>{t('ux.tools.folder.save')}</Button>}>
    <form id="tool-folder-edit" className="space-y-3" onSubmit={event => {
      event.preventDefault();
      if (changed && !stale && !list.save.isPending) void save();
    }}>
      {edit.file ? list.items.map(folder => <label key={folder.id} className="flex min-h-11 items-center gap-3">
        <input type="checkbox" checked={chosen.includes(folder.id)} onChange={event => {
          setChosen(event.target.checked ? [...chosen, folder.id] : chosen.filter(id => id !== folder.id));
        }} />
        {folder.name}
      </label>) : <label className="block space-y-2">
        <span>{t('ux.tools.folder.name')}</span>
        <Input value={name} onChange={event => setName(event.target.value)} maxLength={40} required />
      </label>}
      {taken && !edit.file && <Notice tone="bad">{t('ux.tools.folder.taken')}</Notice>}
      {(stale || error) && <Notice tone="bad">{stale ? t('ux.tools.folder.stale') : error}</Notice>}
    </form>
  </Dialog>;
}
