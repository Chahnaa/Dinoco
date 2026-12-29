import React from 'react';
import { render, screen, within } from '@testing-library/react';
import App from './App';

jest.mock('./api/api', () => {
  const empty = () => Promise.resolve({ data: [] });
  return new Proxy({ API_URL: 'http://test/api' } as Record<string, unknown>, {
    get: (target, key: string) => (key in target ? target[key] : empty),
  });
});

test('renders the header navigation', async () => {
  render(<App />);
  const header = within(await screen.findByRole('banner'));
  expect(header.getByRole('link', { name: /browse movies/i })).toBeInTheDocument();
  expect(header.getByRole('link', { name: /sign in/i })).toBeInTheDocument();
});
