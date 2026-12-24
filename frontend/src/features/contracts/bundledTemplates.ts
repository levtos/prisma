import set0 from '../../../../examples/solar-templates-v2.json';
import set1 from '../../../../examples/sleep-templates-v3.json';
import set2 from '../../../../examples/simulation-templates-v2.json';
import set3 from '../../../../examples/lighting-templates-v1.json';
import set4 from '../../../../examples/activity-templates-v1.json';
import set5 from '../../../../examples/lead-templates-v3.json';
import set6 from '../../../../examples/lighting-templates-v2.json';
import set7 from '../../../../examples/activity-templates-v2.json';
import type { JsonObject } from '@/lib/json';

/** The templates Prisma brings along for installation (the examples of this repository). */
// The first room brightness stays in its file for existing installations; new ones
// get the version that also names the raw readings (#330).
const lighting = [...set3.filter(template => template.type_id !== 'room.dark'), ...set6];
// The same for the work light, which can also end when everyone left (#334).
const activity = [...set4.filter(template => template.type_id !== 'activity.work_light'), ...set7];
export const BUNDLED = [...set0, ...set1, ...set2, ...lighting, ...activity, ...set5] as unknown as (JsonObject & { type_id: string; type_version: number; display_name: string })[];
export const isBundled = (typeId: string) => BUNDLED.some(template => template.type_id === typeId);
