import { t as uiText } from '@/i18n';
import { AlertDialog } from '@base-ui/react/alert-dialog';
import { Dialog as BaseDialog } from '@base-ui/react/dialog';
import { X } from 'lucide-react';
import { useRef, type ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { Button } from './button';

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  size?: 'md' | 'lg' | 'xl';
}

const widths = { md: 'max-w-[510px]', lg: 'max-w-3xl', xl: 'max-w-6xl' };
/** Long forms take the whole phone screen: no clipped corners, the footer clears the home bar. */
const fullscreen = 'max-sm:left-0 max-sm:top-0 max-sm:h-dvh max-sm:max-h-none max-sm:w-full max-sm:max-w-none max-sm:translate-x-0 max-sm:translate-y-0 max-sm:rounded-none max-sm:border-0';
const popup = 'popup-anim fixed left-1/2 top-1/2 z-50 flex max-h-[92dvh] w-[96vw] -translate-x-1/2 -translate-y-1/2 flex-col rounded-[var(--radius-lg)] border border-line bg-panel';
const backdrop = cn('popup-anim fixed inset-0 z-40 bg-[#040817a8]');

export function Dialog({ open, onOpenChange, title, description, children, footer, size = 'md' }: DialogProps) {
  const box = useRef<HTMLDivElement>(null);
  return (
    <BaseDialog.Root open={open} onOpenChange={onOpenChange}>
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className={backdrop} />
        <BaseDialog.Popup
          ref={box}
          // A field that already has the focus (such as the one an issue points to) keeps it.
          initialFocus={() => box.current?.contains(document.activeElement) ? document.activeElement as HTMLElement : true}
          className={cn(popup, size !== 'md' && fullscreen, widths[size])}
        >
          <header className="flex shrink-0 items-start justify-between gap-4 px-6 pb-2 pt-6 max-sm:px-[15px] max-sm:pt-[15px]">
            <div className="min-w-0">
              <BaseDialog.Title className="mt-1.5 text-[21px] font-semibold leading-7">{title}</BaseDialog.Title>
              {description && (
                <BaseDialog.Description className="mt-1 text-sm text-muted">{description}</BaseDialog.Description>
              )}
            </div>
            <BaseDialog.Close render={<Button variant="ghost" size="icon" aria-label={uiText("components.ui.dialog.schlie_en_b808f6")} />}>
              <X size={16} />
            </BaseDialog.Close>
          </header>
          <div className="min-h-0 flex-1 overflow-auto px-6 pb-6 pt-3 max-sm:px-[15px] max-sm:pb-[15px]">{children}</div>
          {footer && <footer className="flex shrink-0 flex-wrap gap-2 rounded-b-[var(--radius-lg)] bg-panel px-6 pb-6 pt-2 max-sm:px-[15px] max-sm:pb-[max(0.75rem,env(safe-area-inset-bottom))]">{footer}</footer>}
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}

interface ConfirmProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description: ReactNode;
  confirmLabel: string;
  tone?: 'primary' | 'danger';
  busy?: boolean;
  onConfirm: () => void;
  children?: ReactNode;
  confirmDisabled?: boolean;
}

/** Explicit confirmation dialog: the default focus is on "Abbrechen", never on the action. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  tone = 'primary',
  busy,
  onConfirm,
  children,
  confirmDisabled,
}: ConfirmProps) {
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Portal>
        {/* A question over an open dialog dims that dialog too. */}
        <AlertDialog.Backdrop className={cn(backdrop, 'z-50')} forceRender />
        <AlertDialog.Popup className={cn(popup, widths.md)}>
          <div className="min-h-0 flex-1 overflow-auto px-6 pb-2 pt-6 max-sm:px-[15px] max-sm:pt-[15px]">
            <AlertDialog.Title className="text-[21px] font-semibold leading-7">{title}</AlertDialog.Title>
            <AlertDialog.Description render={<div />} className="mt-3 text-muted">
              {description}
            </AlertDialog.Description>
            {children && <div className="mt-3">{children}</div>}
          </div>
          <div className="flex flex-wrap gap-2 px-6 pb-6 pt-4 max-sm:px-[15px] max-sm:pb-[15px]">
            <AlertDialog.Close render={<Button variant="secondary" />} autoFocus>
              {uiText("components.ui.dialog.abbrechen_f7ff11")}</AlertDialog.Close>
            <Button variant={tone === 'danger' ? 'danger' : 'primary'} disabled={busy || confirmDisabled} onClick={onConfirm}>
              {confirmLabel}
            </Button>
          </div>
        </AlertDialog.Popup>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
