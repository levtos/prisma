import { viewChecks } from './viewChecks';
import { fileViews } from './views/files';
import { changeViews } from './views/changes';
import { catalogViews } from './views/catalogs';
import { mailboxViews } from './views/mailbox';
import { sourceViews } from './views/sources';
import { settingsViews } from './views/settings';
import { expertViews } from './views/expert';

/**
 * The views of UX part 2 (#323) against the approved pictures, with an invented
 * household: three widths, narrow frame, low window, light theme and keyboard.
 */
viewChecks([...sourceViews, ...catalogViews, ...mailboxViews, ...changeViews, ...fileViews, ...settingsViews, ...expertViews]);
