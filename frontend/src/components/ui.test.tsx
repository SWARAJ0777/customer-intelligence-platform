import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import { Badge, ConfirmDialog, DataTable, EmptyState, ErrorState, FileDropzone, NoDatasetState } from './ui';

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

  it('validates, accepts, and clears files in FileDropzone', () => {
    const onFileChange = vi.fn();
    const { container, rerender } = render(
      <FileDropzone file={null} onFileChange={onFileChange} maxSizeMb={10} />,
    );
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;

    const badFile = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [badFile] } });
    expect(screen.getByRole('alert').textContent).toContain('Unsupported file type');
    expect(onFileChange).toHaveBeenLastCalledWith(null);

    const emptyFile = new File([], 'empty.csv', { type: 'text/csv' });
    fireEvent.change(input, { target: { files: [emptyFile] } });
    expect(screen.getByRole('alert').textContent).toContain('empty');

    const goodFile = new File(['a,b\n1,2\n'], 'sales.csv', { type: 'text/csv' });
    fireEvent.change(input, { target: { files: [goodFile] } });
    expect(onFileChange).toHaveBeenLastCalledWith(goodFile);

    rerender(<FileDropzone file={goodFile} onFileChange={onFileChange} maxSizeMb={10} />);
    expect(screen.getByText('sales.csv')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('Remove selected file'));
    expect(onFileChange).toHaveBeenLastCalledWith(null);
  });

  it('renders NoDatasetState with UCI load and upload actions', () => {
    render(
      <MemoryRouter>
        <NoDatasetState />
      </MemoryRouter>,
    );
    expect(screen.getByText('No active dataset')).toBeTruthy();
    expect(screen.getByText('Load UCI reference dataset')).toBeTruthy();
    expect(screen.getByText('Upload dataset')).toBeTruthy();
  });
});
