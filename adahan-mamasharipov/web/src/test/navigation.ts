import { vi } from "vitest";

/** Shared stand-in for next/navigation: tests read `nav.replace.mock.calls` and set `nav.params`. */
export const nav = {
  replace: vi.fn(),
  push: vi.fn(),
  refresh: vi.fn(),
  params: new URLSearchParams(),
  path: "/test",
};

export const navigationMock = {
  useRouter: () => nav,
  usePathname: () => nav.path,
  useSearchParams: () => nav.params,
};

export function resetNav() {
  nav.replace.mockReset();
  nav.push.mockReset();
  nav.refresh.mockReset();
  nav.params = new URLSearchParams();
}
