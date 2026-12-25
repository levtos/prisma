import { seriesPoints } from '@/features/contracts/historyChanges';
import type { HistoryPoint } from '@/features/contracts/historyModel';
import type { HistoryItem } from '@/lib/types';
import { changesFrom } from './historyServer';

export { changesFrom };
export const pointsOf = (rows: HistoryItem[], contractId: string, name: string, gaps: HistoryItem[] = []): HistoryPoint[] => seriesPoints(changesFrom(rows, gaps, contractId, 0, Date.parse('2100-01-01')), name);
