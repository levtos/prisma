import { CircleCheck } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { t } from '@/i18n';
import { dismissSaved, useSaved } from '@/lib/saved';
import { Actions, ButtonLink, Card, IconBox, TextButton } from './ui/blocks';

/** The confirmed result of a save, shown where the user continues instead of on a page of its own. */
export function SavedCard() {
  const saved = useSaved(); const { pathname } = useLocation(); const from = useRef({ saved, pathname, moves: 0 });
  useEffect(() => {
    const last = from.current;
    if (last.saved !== saved) { from.current = { saved, pathname, moves: 0 }; return; }
    if (last.pathname === pathname) return;
    // The step that follows a save (back to the object) keeps the message, the next one ends it.
    from.current = { saved, pathname, moves: last.moves + 1 };
    if (saved && last.moves >= 1) dismissSaved();
  }, [saved, pathname]);
  if (!saved) return null;
  return <Card role="status">
    <div className="flex items-center gap-3"><IconBox icon={CircleCheck} /><h2 className="ux-h2">{t('ux.save.done')}</h2></div>
    <p className="text-ok">{t('ux.save.done.text')}</p>
    <Actions><ButtonLink primary to="/changes/versions">{t('ux.save.done.state')}</ButtonLink><ButtonLink to="/settings/log">{t('ux.save.done.log')}</ButtonLink><TextButton onClick={dismissSaved}>{t('components.ui.dialog.schlie_en_b808f6')}</TextButton></Actions>
  </Card>;
}
