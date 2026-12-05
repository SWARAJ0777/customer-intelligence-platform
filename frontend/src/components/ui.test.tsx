import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { Badge, ConfirmDialog, DataTable, EmptyState, ErrorState } from './ui';

describe('UI primitives', () => {
  it('renders a badge with its label', () => {
    render(<Badge tone="red">At risk</Badge>);
    expect(screen.getByText('At risk')).toBeTruthy();
  });

  it('shows an empty state message and action', () => {
    render(<EmptyState title="No segments yet" message="Train a model first." action={<button>Train</button>} />);
    expect(screen.getByText('No segments yet')).toBeTruthy();
    expect(screen.getByText('Train a model first.')).toBeTruthy();
    expect(screen.getByText('Train')).toBeTruthy();
  });

  it('invokes retry from the error state', () => {
    const retry = vi.fn();
    render(<ErrorState message="Network failed" retry={retry} />);
    fireEvent.click(screen.getByText('Retry'));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it('paginates and searches table rows', () => {
    const rows = Array.from({ length: 12 }, (_, index) => ({ name: `Item ${index + 1}` }));
    render(
      <DataTable
        columns={[{ key: 'name', label: 'Name' }]}
        rows={rows}
        pageSize={5}
        searchKeys={['name']}
      />,
    );

    expect(screen.getByText('Page 1 of 3')).toBeTruthy();
    expect(screen.getByText('Item 1')).toBeTruthy();
    expect(screen.queryByText('Item 6')).toBeNull();

    fireEvent.click(screen.getByLabelText('Next page'));
    expect(screen.getByText('Page 2 of 3')).toBeTruthy();
    expect(screen.getByText('Item 6')).toBeTruthy();

    fireEvent.change(screen.getByPlaceholderText('Search…'), { target: { value: 'Item 1' } });
    expect(screen.getByText('4 rows')).toBeTruthy();
    expect(screen.getByText('Item 10')).toBeTruthy();
  });

  it('confirms and cancels a dialog', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <ConfirmDialog open title="Delete model?" message="This cannot be undone." onConfirm={onConfirm} onCancel={onCancel} />,
    );
    fireEvent.click(screen.getByText('Confirm'));
    expect(onConfirm).toHaveBeenCalledTimes(1);

    rerender(<ConfirmDialog open={false} title="Delete model?" message="This cannot be undone." onConfirm={onConfirm} onCancel={onCancel} />);
    expect(screen.queryByText('This cannot be undone.')).toBeNull();
  });
});
