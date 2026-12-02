import { t as uiText } from '@/i18n';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { PageLoading } from '@/components/PageLoading';
import { SetupWizard } from '@/setup/SetupWizard';
import { setupRequest, type SetupStatus } from '@/setup/setup';
import { Workbench } from '@/Workbench';
import { ConnectionNotice } from '@/components/ConnectionNotice';
import { browserSession, SessionExpired } from '@/lib/browser-session';

/**
 * The setup status is asked first: before an installation identity exists only
 * the Ingress-only setup routes answer, so nothing else is requested until the
 * assistant is finished (or the operator deliberately opens the workbench).
 */
export function App() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [wizard, setWizard] = useState(true);
  const [manual, setManual] = useState(false);
  const [error, setError] = useState('');

  const { recoveries } = useSyncExternalStore(browserSession.subscribe, browserSession.getSnapshot);
  useEffect(() => {
    if (status) return;
    setError('');
    let cancelled = false;
    setupRequest<SetupStatus>('status')
      .then((value) => {
        if (cancelled) return;
        setStatus(value);
        setWizard(value.phase !== 'completed' || !value.onboarding_complete);
      })
      .catch(failure => {
        if (!cancelled && !(failure instanceof SessionExpired)) setError(uiText("App.einrichtungsstatus_nicht_erreichbar_weboberflach_04e47b"));
      });
    return () => {
      cancelled = true;
    };
  }, [recoveries, status]);

  if (error) {
    return (
      <main className="mx-auto max-w-2xl p-10">
        <PageLoading loading={!error} />
        <ConnectionNotice />
        <p role="alert" className="mt-3 text-bad">{error}</p>
      </main>
    );
  }
  if (!status) {
    return (
      <main className="mx-auto max-w-2xl p-10">
        <PageLoading loading={!error} />
        <ConnectionNotice />
      </main>
    );
  }
  if (wizard) {
    return <><ConnectionNotice /><SetupWizard initial={status} automatic={!manual} oncomplete={() => setWizard(false)} /></>;
  }
  return (
    <Workbench
      onSetup={() => {
        setManual(true);
        setWizard(true);
      }}
    />
  );
}
