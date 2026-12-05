import { describe, expect, it } from 'vitest';
import { dateLabel, humanBytes, money, number, percent, shortDate } from './format';

describe('format helpers', () => {
  it('renders compact currency values', () => {
    expect(money(999)).toBe('$999');
    expect(money(1_500)).toBe('$1.5K');
    expect(money(2_400_000)).toBe('$2.40M');
    expect(money(-1_500)).toBe('-$1.5K');
    expect(money(null)).toBe('—');
  });

  it('renders numbers and percentages safely', () => {
    expect(number(1234)).toBe('1,234');
    expect(number(undefined)).toBe('—');
    expect(percent(0.123)).toBe('12.3%');
    expect(percent(null)).toBe('—');
  });

  it('renders dates and falls back to the raw value', () => {
    expect(dateLabel(null)).toBe('—');
    expect(dateLabel('2024-03-05')).toContain('2024');
    expect(shortDate('2024-03-05')).toContain('2024');
    expect(dateLabel('not-a-date')).toBe('not-a-date');
  });

  it('humanises byte counts', () => {
    expect(humanBytes(0)).toBe('0 bytes');
    expect(humanBytes(512)).toBe('512 bytes');
    expect(humanBytes(2048)).toBe('2 KB');
    expect(humanBytes(5 * 1048576)).toBe('5.0 MB');
  });
});
