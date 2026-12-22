import type { Page } from '@playwright/test';
import type { Scenario } from '../household';

/** One approved picture (docs/ux/mockups/bilder/<key>) and how to reach it in the product. */
export interface View { key: string; path: string; sees: string | RegExp; scenario?: Scenario; act?: (page: Page) => Promise<unknown>; light?: boolean; loading?: boolean }
