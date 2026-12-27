import { useHouseholdList } from '@/lib/householdList';

export interface ToolFolder {
  id: string;
  name: string;
  files: string[];
}

export const useToolFolders = () => useHouseholdList<ToolFolder>('tool_folders');

/** Families from the approved assignment, in display order. */
export const themes = {
  climate: [
    'tool:absolute_humidity_float', 'tool:apparent_temperature_float', 'tool:dew_point', 'tool:climate_sensor_set',
    'tool:dew_point_float', 'tool:dew_point_exact', 'tool:heating_demand', 'tool:heating_curve',
    'tool:comfort_choice', 'tool:comfort_check', 'tool:comfort_setup', 'climate_absolute_humidity',
    'climate_apparent_temperature', 'climate_dew_point', 'room_comfort',
  ],
  calendar: [
    'tool:occasions', 'tool:current_part', 'tool:day_kind', 'tool:party_day', 'tool:phase_times', 'tool:plain_day',
    'tool:season_limits', 'tool:sun_times', 'tool:today', 'tool:weekday', 'activity_homeoffice',
    'calendar_day', 'day_kind_of_today', 'day_phase',
  ],
  light: [
    'tool:bright_switch', 'tool:calm_darkness', 'tool:window_radiation_float', 'brightness',
    'climate_expected_radiation', 'room_is_dark',
  ],
  sleep: ['tool:bed_flow', 'sleep_flow'],
  home: [
    'tool:all_closed', 'tool:press_switch', 'tool:double_press', 'tool:open_door', 'tool:min_duration',
    'double_tap', 'windows_closed',
  ],
  numbers: [
    'tool:daily_counter', 'tool:daily_sum', 'tool:code_names', 'tool:majority_choice', 'tool:priority_choice',
    'tool:minutes_to_seconds', 'tool:mean_window', 'daily_use', 'majority_vote',
  ],
  checks: ['tool:hours_to_minutes', 'tool:jump_check', 'tool:missing_report', 'tool:open_problems'],
  media: ['tool:titles_today'],
};

const themeByFile = new Map(Object.entries(themes).flatMap(([theme, files]) => files.map(file => [file, theme])));
export const themeOf = (file: string) => themeByFile.get(file) ?? 'other';
