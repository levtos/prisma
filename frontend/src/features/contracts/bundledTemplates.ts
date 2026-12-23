import set0 from '../../../../examples/solar-templates-v2.json';
import set1 from '../../../../examples/sleep-templates-v3.json';
import set2 from '../../../../examples/simulation-templates-v2.json';
import set3 from '../../../../examples/lighting-templates-v1.json';
import set4 from '../../../../examples/activity-templates-v1.json';
import set5 from '../../../../examples/lead-templates-v3.json';
import type { JsonObject } from '@/lib/json';

/** The templates Prisma brings along for installation (the examples of this repository). */
export const BUNDLED = [...set0, ...set1, ...set2, ...set3, ...set4, ...set5] as unknown as (JsonObject & { type_id: string; type_version: number; display_name: string })[];
export const isBundled = (typeId: string) => BUNDLED.some(template => template.type_id === typeId);
