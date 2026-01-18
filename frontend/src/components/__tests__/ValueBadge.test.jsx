import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import ValueBadge from '../ValueBadge';
import React from 'react';

describe('ValueBadge', () => {
  it('renders badge for high EV (>10%)', () => {
    render(<ValueBadge ev={0.15} edgePercentage={15} />);
    const badge = screen.getByText(/\+15\.0% EV/);
    expect(badge).toHaveClass('bg-success');
  });

  it('does not render for low EV (<5%)', () => {
    const { container } = render(<ValueBadge ev={0.03} edgePercentage={3} />);
    expect(container.firstChild).toBeNull();
  });

  it('renders different colors based on edge', () => {
    // Test color thresholds
    const { rerender } = render(<ValueBadge ev={0.12} edgePercentage={12} />);
    expect(screen.getByText(/\+12\.0% EV/)).toHaveClass('bg-success');

    rerender(<ValueBadge ev={0.08} edgePercentage={8} />);
    expect(screen.getByText(/\+8\.0% EV/)).toHaveClass('bg-info');
  });
});
