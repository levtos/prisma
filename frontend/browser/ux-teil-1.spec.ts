import { contractViews } from './views/contracts';
import { dayViews } from './views/day';
import { detailViews } from './views/detail';
import { overviewViews } from './views/overview';
import { viewChecks } from './viewChecks';
import { savingViews } from './views/saving';
import { wakeViews } from './views/wake';

/**
 * The views of UX part 1 (#322) against the approved pictures: every view opens
 * at 360, 768 and 1280 px with an invented household and never scrolls sideways.
 */
viewChecks([...overviewViews, ...dayViews, ...contractViews, ...detailViews, ...wakeViews, ...savingViews]);
