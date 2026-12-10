import { describe, expect, it } from 'vitest';
import { api, apiPath } from './api';

describe('api path handling', () => {
  it('strips a leading /api so axios baseURL is not duplicated', () => {
    expect(apiPath('/api/analytics/dashboard')).toBe('/analytics/dashboard');
    expect(apiPath('/api')).toBe('/');
    expect(apiPath('/datasets')).toBe('/datasets');
  });

  it('extracts a human-readable error message', () => {
    expect(api.message({ response: { status: 413 } })).toContain('413 Payload Too Large');
    expect(api.message({ response: { data: { detail: 'Dataset not found.' } } })).toBe('Dataset not found.');
    expect(api.message({ response: { data: { detail: [{ msg: 'Field required' }, { msg: 'Invalid type' }] } } })).toBe('Field required; Invalid type');
    expect(api.message({ code: 'ECONNABORTED' })).toContain('timed out');
    expect(api.message({ message: 'Network error' })).toBe('Network error');
    expect(api.message({})).toBe('Something went wrong. Please try again.');
  });
});
